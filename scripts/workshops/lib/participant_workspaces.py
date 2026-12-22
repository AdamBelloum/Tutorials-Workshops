"""Find, stop and delete participant JupyterHub workspaces by their owner.

Runs on the control plane; lib/participant-workspaces.sh sends it there.
A workspace is the persistent volume (PVC) behind a JupyterHub home folder.
KubeSpawner records the owner of every workspace and server in the
hub.jupyter.org/username annotation. Volume names are not used to decide who
owns a workspace, because a chart upgrade can change them.

Owners are participants (group_NN, also when the worker has left the
inventory), administrators (from the deployed JupyterHub release), or
unexpected. Unexpected owners stop every operation before anything changes.

delete-users removes the participants from JupyterHub's own database. It is
part of deleting the participant accounts. JupyterHub adds a user again at the
next login.
"""
import json
import re
import subprocess
import sys

OWNER = "hub.jupyter.org/username"
PARTICIPANT = re.compile(r"group_[0-9]{2,}")
VOLUME = ("singleuser-storage", "claim-")
SERVER = ("singleuser-server", "jupyter-")

# Runs inside the hub container; arguments: base URL, participant pattern.
# Users are deleted through JupyterHub's API, because the running hub keeps
# them in memory. The API needs a token: this one can only list and delete
# users, expires after five minutes and is removed at the end.
DELETE_USERS = r'''
import re, sys
from urllib.parse import quote
from urllib.request import Request, urlopen
from jupyterhub import orm

base_url, pattern = sys.argv[1:]
db = orm.new_session_factory("sqlite:////srv/jupyterhub/jupyterhub.sqlite")()

def participants():
    db.expire_all()
    return sorted(u.name for u in db.query(orm.User) if re.fullmatch(pattern, u.name))

names = participants()
if names:
    admin = db.query(orm.User).filter_by(admin=True).order_by(orm.User.id).first()
    if admin is None:
        sys.exit("no administrator in the JupyterHub database")
    token = admin.new_api_token(
        note="workshop reset", expires_in=300, scopes=["list:users", "delete:users"])
    try:
        for name in names:
            urlopen(Request(
                f"http://127.0.0.1:8081{base_url}hub/api/users/{quote(name)}",
                method="DELETE", headers={"Authorization": f"token {token}"},
            ), timeout=60).close()
            print(name)
    finally:
        db.expire_all()
        found = orm.APIToken.find(db, token)
        if found is not None:
            db.delete(found)
            db.commit()
if participants():
    sys.exit("still present after deletion: " + ", ".join(participants()))
'''


class WorkspaceError(Exception):
    pass


def run(command, timeout=60):
    try:
        result = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise WorkspaceError(f"{command[0]} did not complete: {error}") from None
    if result.returncode != 0:
        raise WorkspaceError(
            f"{command[0]} failed: {result.stderr.strip() or 'no error text'}"
        )
    return result.stdout


def load(command):
    # Never print the output: Helm values can contain secrets.
    try:
        return json.loads(run(command))
    except ValueError:
        raise WorkspaceError(f"{command[0]} returned invalid JSON") from None


class Workspaces:
    def __init__(self, namespace):
        self.namespace = namespace
        self.kubectl = ["k3s", "kubectl", "-n", namespace]
        self._administrators = None
        self._values = None

    def values(self):
        if self._values is None:
            self._values = load([
                "helm", "--kubeconfig", "/etc/rancher/k3s/k3s.yaml",
                "-n", self.namespace, "get", "values", "jhub", "-o", "json",
            ])
        return self._values

    def administrators(self):
        if self._administrators is None:
            try:
                users = self.values()["hub"]["config"]["Authenticator"]["admin_users"]
            except (KeyError, TypeError):
                users = None
            if not isinstance(users, list):
                raise WorkspaceError(
                    "the JupyterHub release has no administrator list"
                )
            self._administrators = set(users)
        return self._administrators

    def find(self, resource, kind):
        """Return {participant|administrator|unexpected: [(name, owner)]}."""
        component, prefix = kind
        listing = load(self.kubectl + ["get", resource, "-o", "json"])
        if not isinstance(listing, dict) or not isinstance(
            listing.get("items"), list
        ):
            raise WorkspaceError(f"could not read the {resource} list")
        found = {"participant": [], "administrator": [], "unexpected": []}
        for item in listing["items"]:
            metadata = item["metadata"]
            name = metadata["name"]
            owner = (metadata.get("annotations") or {}).get(OWNER)
            labels = metadata.get("labels") or {}
            if not (
                owner
                or labels.get("component") == component
                or name.startswith(prefix)
            ):
                continue
            if owner and PARTICIPANT.fullmatch(owner):
                group = "participant"
            elif owner and owner in self.administrators():
                group = "administrator"
            else:
                group = "unexpected"
            found[group].append((name, owner or "no owner"))
        return found

    def volumes(self):
        return self.find("pvc", VOLUME)

    def servers(self):
        return self.find("pods", SERVER)

    def delete(self, resource, items):
        if items:
            run(
                self.kubectl + ["delete", resource]
                + [name for name, _ in items]
                + ["--wait=true", "--timeout=180s"],
                timeout=240,
            )

    def delete_users(self):
        try:
            base_url = self.values()["hub"].get("baseUrl", "/")
        except (KeyError, TypeError, AttributeError):
            raise WorkspaceError("the JupyterHub release has no hub settings") from None
        return run(
            self.kubectl + [
                "exec", "deploy/hub", "--", "python3", "-c", DELETE_USERS,
                base_url.rstrip("/") + "/", PARTICIPANT.pattern,
            ],
            timeout=240,
        ).split()


def describe(items):
    return ", ".join(f"{name} (owner: {owner})" for name, owner in items)


def refuse_unexpected(*groups):
    unexpected = [item for found in groups for item in found["unexpected"]]
    if unexpected:
        raise WorkspaceError(
            "workspaces or servers that belong to neither a participant nor "
            f"an administrator: {describe(unexpected)}. Nothing was deleted "
            "by this step; check who owns them first"
        )


def refuse_running(servers):
    if servers["participant"]:
        raise WorkspaceError(
            "participant servers are still running: "
            + describe(servers["participant"])
        )


def show_status(workspaces):
    volumes = workspaces.volumes()
    if volumes["unexpected"]:
        print("Unexpected workspaces: " + describe(volumes["unexpected"]))
        status = "unexpected"
    else:
        status = "present" if volumes["participant"] else "clean"
    print(f"participant_workspace_status={status}")


def stop_servers(workspaces):
    servers = workspaces.servers()
    refuse_unexpected(workspaces.volumes(), servers)
    if not servers["participant"]:
        print("No participant servers are running.")
        return
    print("Stopping participant servers: " + describe(servers["participant"]))
    workspaces.delete("pod", servers["participant"])
    print("Participant servers stopped.")


def show_plan(workspaces):
    volumes, servers = workspaces.volumes(), workspaces.servers()
    refuse_unexpected(volumes, servers)
    refuse_running(servers)
    for name, owner in volumes["participant"]:
        print(f"Would delete participant workspace: {name} (owner: {owner})")
    if not volumes["participant"]:
        print("No participant workspaces exist.")
    show_kept(volumes)


def show_kept(volumes):
    for name, owner in volumes["administrator"]:
        print(f"Keeping administrator workspace: {name} (owner: {owner})")


def delete_workspaces(workspaces):
    volumes, servers = workspaces.volumes(), workspaces.servers()
    refuse_unexpected(volumes, servers)
    refuse_running(servers)
    for name, owner in volumes["participant"]:
        print(f"Deleting participant workspace: {name} (owner: {owner})")
    workspaces.delete("pvc", volumes["participant"])

    # Look at every workspace again, not only at the ones just deleted.
    volumes, servers = workspaces.volumes(), workspaces.servers()
    left = [
        item for found in (volumes, servers)
        for item in found["participant"] + found["unexpected"]
    ]
    if left:
        raise WorkspaceError("still present after deletion: " + describe(left))
    show_kept(volumes)
    print("Verified: no participant workspaces or servers remain.")


def delete_users(workspaces):
    # Deleting a user also deletes a workspace, so there must be none left.
    volumes, servers = workspaces.volumes(), workspaces.servers()
    refuse_running(servers)
    if volumes["participant"]:
        raise WorkspaceError(
            "participant workspaces still exist: " + describe(volumes["participant"]))
    names = workspaces.delete_users()
    for name in names:
        print(f"Deleted JupyterHub user: {name}")
    print("Verified: no participants remain in the JupyterHub database.")


OPERATIONS = {
    "status": show_status,
    "stop-servers": stop_servers,
    "plan": show_plan,
    "delete": delete_workspaces,
    "delete-users": delete_users,
}


def main(arguments):
    if len(arguments) != 2 or arguments[0] not in OPERATIONS:
        print("Usage: OPERATION NAMESPACE", file=sys.stderr)
        return 2
    try:
        OPERATIONS[arguments[0]](Workspaces(arguments[1]))
    except WorkspaceError as error:
        print(f"ERROR: Participant workspaces: {error}.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
