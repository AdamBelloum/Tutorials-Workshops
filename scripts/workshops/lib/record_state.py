"""List what exists on one machine, one item per line. Read-only.

record-state.sh runs this on the organiser machine, the control plane and
every worker. Anything that cannot be read is an error, never "nothing found".
Contents are not printed: files are identified by a short checksum, and files
in secret locations by name only.

Usage: record_state.py ROLE LABEL [ORGANISER_REPOSITORY | EXTRA_FOLDER...]
ROLE is organiser, control-plane or worker.
"""
import base64
import glob
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys

# Change on their own, or only repeat another item in the list.
VOLATILE = {
    "componentstatuses", "controllerrevisions.apps", "endpoints",
    "endpointslices.discovery.k8s.io", "events", "events.events.k8s.io",
    "leases.coordination.k8s.io", "replicasets.apps",
    "certificaterequests.cert-manager.io", "orders.acme.cert-manager.io",
}
STATE_KEYS = (
    "workshop_type", "workshop_module", "mode", "solutions_released",
    "cleanup_status",
)
FOLDERS = ["/opt/digitafrica"]
FOLDER_PATTERNS = [
    "/home/*/fl-workshop",
    "/var/lib/digitafrica*", "/etc/systemd/system/fl-workshop*",
]
TOP_LEVEL = ["/opt/*", "/srv/*"]
# Home and temporary folders also hold personal files: list only names that
# point to a workshop.
WORKSHOP_NAME = re.compile(
    r"(?<![A-Za-z])(digitafrica|workshop|spark|livy|module3|m3|hpc)(?![A-Za-z])"
)
STORAGE = "/var/lib/rancher/k3s/storage"
SERVICES = ["*workshop*", "*digitafrica*", "*flower*", "*spark*", "*livy*"]
# Installed software: record that it exists, not its thousands of files.
COLLAPSED = {"venv", ".venv", "site-packages", "node_modules"}
HUB_USERS = (
    "import sqlite3; "
    "db = sqlite3.connect('file:/srv/jupyterhub/jupyterhub.sqlite?mode=ro', uri=True); "
    "print('\\n'.join(row[0] for row in db.execute('select name from users')))"
)


class StateError(Exception):
    pass


def run(*command):
    try:
        result = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise StateError(f"{command[0]} did not complete: {error}") from None
    if result.returncode != 0:
        raise StateError(
            f"{' '.join(command[:4])} failed: {result.stderr.strip()[:500]}"
        )
    return result.stdout.splitlines()


def checksum(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()[:12]


def raise_error(error):
    raise error


def files(folder, names_only=False):
    """Yield every file, link and empty folder below folder."""
    if not os.path.lexists(folder):
        return
    if not os.path.isdir(folder) or os.path.islink(folder):
        yield describe(folder, names_only)
        return
    for parent, folders, names in os.walk(folder, onerror=raise_error):
        if not folders and not names:
            yield f"folder {parent}/ (empty)"
        for name in sorted(folders):
            path = os.path.join(parent, name)
            if name in COLLAPSED:
                yield f"folder {path}/ (contents not listed)"
            elif os.path.islink(path):
                yield describe(path, names_only)
        folders[:] = [
            name for name in folders if name not in COLLAPSED | {"__pycache__"}
        ]
        for name in names:
            yield describe(os.path.join(parent, name), names_only)


def describe(path, names_only):
    mode = os.lstat(path).st_mode
    if stat.S_ISLNK(mode):
        return f"link {path} -> {os.readlink(path)}"
    if names_only or path.endswith(".log") or not stat.S_ISREG(mode):
        return f"file {path}"
    return f"file {path} {checksum(path)}"


def temporary_files():
    for folder in ("/tmp", "/var/tmp"):
        for name in os.listdir(folder):
            if WORKSHOP_NAME.search(name):
                yield f"temporary {folder}/{name}"


def machine(extra_folders):
    folders = set(FOLDERS + extra_folders)
    for pattern in FOLDER_PATTERNS:
        folders.update(glob.glob(pattern))
    for folder in sorted(folders):
        yield from files(folder)
    for pattern in TOP_LEVEL:
        for path in glob.glob(pattern):
            yield f"top-level {path}"
    for path in glob.glob("/home/*/*"):
        if WORKSHOP_NAME.search(os.path.basename(path)):
            yield f"home {path}"
    yield from temporary_files()
    if os.path.isdir(STORAGE):
        for name in os.listdir(STORAGE):
            # pvc-<id>_<namespace>_<claim>: the id is new for every volume.
            yield "volume-data " + name.partition("_")[2].replace("_", "/", 1)
    for line in run(
        "systemctl", "list-units", "--all", "--plain", "--no-legend",
        "--no-pager", *SERVICES,
    ):
        fields = line.split()
        # Mounts of running pods have a new name for every pod.
        if fields and not fields[0].endswith(".mount"):
            yield f"service {fields[0]} {fields[2]}"
    yield from docker()


def docker():
    if shutil.which("docker") is None:
        yield "docker not installed"
        return
    yield "docker installed"
    for kind, command in (
        ("container", ("ps", "-a", "--format", "{{.Names}} ({{.Image}})")),
        ("volume", ("volume", "ls", "-q")),
        ("network", ("network", "ls", "--filter", "type=custom",
                     "--format", "{{.Name}}")),
        ("image", ("images", "--format", "{{.Repository}}:{{.Tag}}")),
    ):
        for line in run("docker", *command):
            yield f"docker-{kind} {line}"


def kubernetes(namespace):
    kubectl = ("k3s", "kubectl")
    resources = [
        name for name in run(
            *kubectl, "api-resources", "--verbs=list", "-o", "name"
        )
        if name not in VOLATILE and not name.endswith(".metrics.k8s.io")
    ]
    if not resources:
        raise StateError("Kubernetes reported no resource types")
    columns = ",".join((
        "KIND:.kind", "NAMESPACE:.metadata.namespace", "NAME:.metadata.name",
        "OWNER:.metadata.ownerReferences[0].kind", "TYPE:.type",
        "CLAIM:.spec.claimRef.name",
    ))
    for line in run(
        *kubectl, "get", ",".join(resources), "-A", "--no-headers",
        "-o", "custom-columns=" + columns,
    ):
        fields = line.split()
        if len(fields) != 6:
            raise StateError("Unexpected Kubernetes output")
        kind, space, name, owner, secret_type, claim = fields
        if name.startswith("system:") or (kind == "Pod" and owner != "<none>"):
            continue  # Built-in roles; pods that their controller recreates.
        if kind == "Secret" and secret_type == "helm.sh/release.v1":
            kind, name = "HelmRelease", name.split(".")[4]
        if kind == "PersistentVolume":
            name = f"for {claim}"
        yield f"kubernetes {kind} {'-' if space == '<none>' else space}/{name}"

    state = json.loads("\n".join(run(
        *kubectl, "-n", namespace, "get", "configmap",
        "digitafrica-workshop-state", "-o", "json",
    )))["data"]
    for key in STATE_KEYS:
        yield f"workshop-state {key}={state.get(key, '(absent)')}"

    for name in run(
        *kubectl, "-n", namespace, "exec", "deploy/hub", "--",
        "python3", "-c", HUB_USERS,
    ):
        yield f"jupyterhub-user {name}"


def organiser(repository):
    yield from files(os.path.join(repository, "data"))
    yield from files(os.path.join(repository, "secrets"), names_only=True)
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    yield from files(os.path.join(state, "digitafrica"))
    yield from temporary_files()
    # Everything else in the repository folder that Git does not track.
    for line in run(
        "git", "-C", repository, "status", "--porcelain", "--ignored",
        "--untracked-files=all",
    ):
        if "__pycache__" not in line and not line.endswith(".pyc"):
            yield f"repository {line.strip()}"


def main(arguments):
    role, label, *rest = arguments
    try:
        if role == "organiser":
            items = set(organiser(*rest))
        elif role == "control-plane":
            items = set(machine(rest[1:])) | set(kubernetes(rest[0]))
        elif role == "worker":
            items = set(machine(rest))
        else:
            raise StateError(f"unknown role {role}")
    except (StateError, OSError, ValueError, KeyError) as error:
        print(f"ERROR: {label}: could not record the state: {error}", file=sys.stderr)
        return 1
    text = "".join(f"{label} | {item}\n" for item in sorted(items))
    if role == "organiser":
        sys.stdout.write(text)
    else:
        # One marked line survives the text that Ansible prints around it.
        encoded = base64.b64encode(text.encode()).decode()
        print(f"RECORDED-STATE:{encoded}:END")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
