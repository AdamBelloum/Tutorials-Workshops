"""Participant workspace tests against a fake cluster; no deployment access.

The real shell callers build the remote script, which runs locally with fake
k3s and helm commands on PATH.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKSHOPS = ROOT / "scripts/workshops"
RESET = (WORKSHOPS / "reset-workshops.sh").read_text()

FAKE_K3S = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
state_file = Path(os.environ["FAKE_CLUSTER"])
state = json.loads(state_file.read_text())
args = sys.argv[1:]
assert args[:3] == ["kubectl", "-n", "test"], args
args = args[3:]
if args[0] == "get":
    if state.get("fail_get") == args[1]:
        sys.exit("connection refused")
    if state.get("fail_get_after_delete") and state["deleted"]:
        sys.exit("connection refused")
    print(json.dumps({"items": state[args[1]]}))
elif args[0] == "delete":
    kind = {"pod": "pods", "pvc": "pvc"}[args[1]]
    names = [arg for arg in args[2:] if not arg.startswith("--")]
    state["deleted"] += names
    if not state.get("ignore_delete"):
        state[kind] = [
            item for item in state[kind] if item["metadata"]["name"] not in names
        ]
    state["pvc"] += state.pop("appears_on_delete", [])
    state_file.write_text(json.dumps(state))
elif args[0] == "exec":
    assert args[1:5] == ["deploy/hub", "--", "python3", "-c"], args
    assert args[6:] == [state.get("hub_url", "/"), "group_[0-9]{2,}"], args
    compile(args[5], "hub", "exec")
    if state.get("fail_exec"):
        sys.exit("still present after deletion: group_01")
    print("\n".join(state.get("hub_users", [])))
else:
    sys.exit("unexpected: " + repr(args))
'''
FAKE_HELM = r'''#!/usr/bin/env python3
import json, os
from pathlib import Path
print(Path(os.environ["FAKE_CLUSTER"]).with_name("values.json").read_text())
'''


def item(name, owner=None, component=None):
    metadata = {"name": name}
    if owner:
        metadata["annotations"] = {"hub.jupyter.org/username": owner}
    if component:
        metadata["labels"] = {"component": component}
    return {"metadata": metadata}


def volume(name, owner=None):
    return item(name, owner, "singleuser-storage")


def server(name, owner=None):
    return item(name, owner, "singleuser-server")


PLATFORM_PVC = [item("hub-db-dir", component="hub")]
PLATFORM_PODS = [item("hub-1", component="hub"), item("proxy-1", component="proxy")]
ADMIN_VALUES = {
    "hub": {"config": {"Authenticator": {"admin_users": ["admin"]}}},
    "secret": "DO-NOT-PRINT",
}


def run(call, pvc=(), pods=(), values=ADMIN_VALUES, **state):
    """Run shell code with the real helper; return (result, deleted names)."""
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        for name, text in (("k3s", FAKE_K3S), ("helm", FAKE_HELM)):
            (directory / name).write_text(text)
            (directory / name).chmod(0o755)
        cluster = directory / "cluster.json"
        cluster.write_text(json.dumps({
            "pvc": PLATFORM_PVC + list(pvc), "pods": PLATFORM_PODS + list(pods),
            "deleted": [], **state,
        }))
        (directory / "values.json").write_text(json.dumps(values))
        result = subprocess.run(
            ["bash", "-c", '''
set -euo pipefail
DIGITAFRICA_NAMESPACE=test
run_deployment_remote() { printf '%s' "$1" | bash; }
fail() { printf 'FAIL %s\\n' "$*" >&2; exit 1; }
source "$WORKSHOPS/lib/participant-workspaces.sh"
''' + call],
            env=dict(
                os.environ, FAKE_CLUSTER=str(cluster), WORKSHOPS=str(WORKSHOPS),
                PATH=temporary + os.pathsep + os.environ["PATH"],
            ),
            capture_output=True, text=True, timeout=30,
        )
        return result, json.loads(cluster.read_text())["deleted"]


def operation(name, **cluster):
    return run(f"run_participant_workspaces {name}", **cluster)


class DeleteTests(unittest.TestCase):
    def assert_refused(self, result, deleted, text, expected_deleted=()):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(text, result.stderr)
        self.assertEqual(deleted, list(expected_deleted))
        self.assertNotIn("Verified", result.stdout)

    def test_deletes_participants_and_keeps_administrators(self):
        result, deleted = operation("delete", pvc=[
            volume("claim-group-01---fb8bc378", "group_01"),
            volume("claim-admin", "admin"),
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(deleted, ["claim-group-01---fb8bc378"])
        self.assertIn("Keeping administrator workspace: claim-admin", result.stdout)
        self.assertIn("Verified", result.stdout)

    def test_changed_naming_scheme_is_still_found(self):
        result, deleted = operation(
            "delete", pvc=[volume("home-9f2c", "group_02")]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(deleted, ["home-9f2c"])

    def test_unknown_or_missing_owner_stops_before_deleting(self):
        for odd in (
            volume("claim-x", "someone"), volume("home-x"), item("claim-group-02---a"),
        ):
            with self.subTest(volume=odd["metadata"]["name"]):
                result, deleted = operation(
                    "delete", pvc=[volume("claim-1", "group_01"), odd]
                )
                self.assert_refused(result, deleted, odd["metadata"]["name"])

    def test_running_participant_server_stops_before_deleting(self):
        result, deleted = operation(
            "delete", pvc=[volume("claim-1", "group_01")],
            pods=[server("jupyter-1", "group_01")],
        )
        self.assert_refused(result, deleted, "still running")

    def test_failed_queries_are_errors_not_nothing_to_delete(self):
        for resource in ("pvc", "pods"):
            with self.subTest(resource=resource):
                result, deleted = operation(
                    "delete", pvc=[volume("claim-1", "group_01")],
                    fail_get=resource,
                )
                self.assert_refused(result, deleted, "connection refused")

    def test_failed_verification_is_an_error(self):
        result, deleted = operation(
            "delete", pvc=[volume("claim-1", "group_01")],
            fail_get_after_delete=True,
        )
        self.assert_refused(result, deleted, "connection refused", ["claim-1"])

    def test_volume_left_after_deletion_is_an_error(self):
        cases = (
            {"ignore_delete": True},
            {"appears_on_delete": [volume("claim-2", "group_02")]},
        )
        for case in cases:
            with self.subTest(case=case):
                result, deleted = operation(
                    "delete", pvc=[volume("claim-1", "group_01")], **case
                )
                self.assert_refused(
                    result, deleted, "still present after deletion", ["claim-1"]
                )

    def test_missing_administrator_list_is_an_error_without_leaking_values(self):
        result, deleted = operation(
            "delete", pvc=[volume("claim-admin", "admin")],
            values={"secret": "DO-NOT-PRINT"},
        )
        self.assert_refused(result, deleted, "no administrator list")
        self.assertNotIn("DO-NOT-PRINT", result.stdout + result.stderr)

    def test_no_workspaces_is_verified_success(self):
        result, deleted = operation("delete")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(deleted, [])


class ResetStopTests(unittest.TestCase):
    """The master reset's own function, extracted from the script."""
    FUNCTION = re.search(
        r"(?ms)^stop_selected_participant_servers\(\) \{\n.*?^\}", RESET
    ).group(0)

    def stop(self, **cluster):
        return run(
            self.FUNCTION + "\nstop_selected_participant_servers\necho NEXT-STEP",
            **cluster,
        )

    def test_stops_participants_only(self):
        result, deleted = self.stop(pods=[
            server("jupyter-1", "group_01"), server("jupyter-7", "group_07"),
            server("jupyter-admin", "admin"),
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(deleted, ["jupyter-1", "jupyter-7"])
        self.assertIn("NEXT-STEP", result.stdout)

    def test_unexpected_volume_stops_the_reset_first(self):
        result, deleted = self.stop(
            pvc=[volume("claim-x", "someone")],
            pods=[server("jupyter-1", "group_01")],
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(deleted, [])
        self.assertIn("claim-x", result.stderr)
        self.assertNotIn("NEXT-STEP", result.stdout)


class DeleteWorkspacesActionTests(unittest.TestCase):
    """start_new_cohort "" is what the reset calls as delete-workspaces."""
    def delete_workspaces(self, answer="yes", **cluster):
        return run(f'''
print_heading() {{ :; }}
log() {{ printf '%s\\n' "$*"; }}
confirm() {{ [[ {answer} == yes ]]; }}
resolve_participant_workers() {{ WORKSHOP_GROUP_IDS=(group_01); }}
ASSUME_COHORT_RESET=false
source "$WORKSHOPS/federated-learning/prepare-workshop.sh"
start_new_cohort ""
''', **cluster)

    def test_group_that_left_the_inventory_is_deleted_too(self):
        result, deleted = self.delete_workspaces(pvc=[
            volume("claim-1", "group_01"), volume("claim-3", "group_03"),
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(deleted, ["claim-1", "claim-3"])

    def test_declined_confirmation_lists_but_deletes_nothing(self):
        result, deleted = self.delete_workspaces(
            answer="no", pvc=[volume("claim-1", "group_01")]
        )
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("Would delete participant workspace: claim-1", result.stdout)
        self.assertEqual(deleted, [])

    def test_failure_is_passed_on(self):
        result, deleted = self.delete_workspaces(
            pvc=[volume("claim-1", "group_01")], ignore_delete=True
        )
        self.assertNotEqual(result.returncode, 0)


class DeleteUsersTests(unittest.TestCase):
    """The part that runs inside the hub container is replaced by a fake."""
    def test_deleted_users_are_listed(self):
        for base_url, expected in ((None, "/"), ("/jupyter", "/jupyter/"),
                                   ("/jupyter/", "/jupyter/")):
            with self.subTest(base_url=base_url):
                hub = dict(ADMIN_VALUES["hub"])
                if base_url:
                    hub["baseUrl"] = base_url
                result, deleted = operation(
                    "delete-users", values={"hub": hub}, hub_url=expected,
                    hub_users=["group_01", "group_07"],
                    pvc=[volume("claim-admin", "admin")])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(deleted, [])
                self.assertIn("Deleted JupyterHub user: group_01", result.stdout)
                self.assertIn("Deleted JupyterHub user: group_07", result.stdout)

    def test_no_participants_is_success(self):
        result, _ = operation("delete-users")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("Deleted", result.stdout)
        self.assertIn("Verified", result.stdout)

    def test_refused_while_a_workspace_or_server_exists(self):
        for cluster in ({"pvc": [volume("claim-1", "group_01")]},
                        {"pods": [server("jupyter-1", "group_01")]}):
            with self.subTest(cluster=cluster):
                # The fake hub would fail, so only the refusal gives this message.
                result, _ = operation("delete-users", fail_exec=True, **cluster)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("still", result.stderr)
                self.assertNotIn("still present after deletion", result.stderr)

    def test_hub_failure_is_an_error(self):
        result, _ = operation("delete-users", fail_exec=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("still present after deletion: group_01", result.stderr)
        self.assertNotIn("Verified", result.stdout)

    def test_reset_deletes_users_only_with_the_accounts(self):
        call = "run_participant_workspaces delete-users"
        self.assertEqual(RESET.count(call), 1)
        block = RESET[RESET.index('"$COHORT_HELPER" "${workspace_args[@]}"'):
                      RESET.index("# BEGIN NEUTRAL RESET RECONCILIATION")]
        accounts, kept = block.split("\nelse\n")
        self.assertIn('if [[ "$ACCOUNT_ACTION" == delete ]]', accounts)
        self.assertLess(accounts.index('"$IDENTITY_RESET_HELPER"'), accounts.index(call))
        self.assertNotIn(call, kept)


if __name__ == "__main__":
    unittest.main(verbosity=2)
