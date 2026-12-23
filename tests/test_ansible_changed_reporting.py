"""Tier 2 tasks report "changed" only for real changes; k3s is a fake."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "roles/k8s_apps/tasks"
SHELL = "ansible.builtin.shell"
# Helm makes a new release every time, so these are always a change.
HELM_UPGRADES = {
    "Install cert-manager via Helm (Let's Encrypt)",
    "Install/upgrade JupyterHub via Helm (NodePort)",
    "Install cert-manager for managed Let's Encrypt identity TLS",
}
FAKE_K3S = r"""#!/usr/bin/env bash
arguments="$*"
[[ -z "${FAKE_FAILURE:-}" ]] || { echo 'connection refused' >&2; exit 1; }
case "$arguments" in
  *--dry-run=client*) printf 'kind: Fake\nmetadata:\n  creationTimestamp: null\n  name: x\n' ;;
  *'apply -f -')
    # Seen on fs2: with an empty date, kubectl never reports "unchanged".
    if grep -q '^  creationTimestamp: null$'; then echo 'first/one configured'
    else echo 'first/one unchanged'; fi
    echo "second/two $FAKE_RESULT" ;;
  *apply*) echo 'first/one unchanged'; echo "second/two $FAKE_RESULT" ;;
  *'get ns'*|*'get namespace'*) [[ "$FAKE_RESULT" == unchanged ]] ;;
  *'create ns'*|*'create namespace'*) echo 'namespace/x created' ;;
  *'get deploy'*) printf 'hub proxy ' ;;
  *'rollout status'*) echo 'successfully rolled out' ;;
  *'delete namespace'*)
    echo "$arguments" >>"$FAKE_CALLS"
    [[ "$FAKE_RESULT" == unchanged ]] || echo 'namespace "x" deleted' ;;
  *) echo "unexpected: $arguments" >&2; exit 9 ;;
esac
"""


def load(name):
    return yaml.safe_load((TASKS / name).read_text())


class ChangedReportingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.stage = self.folder / "stage"
        self.stage.mkdir()
        fake = self.folder / "bin/k3s"
        fake.parent.mkdir()
        fake.write_text(FAKE_K3S)
        fake.chmod(0o755)
        (self.folder / "secret").write_text("value\n")

    def run_tasks(self, tasks, result, **environment):
        """Run tasks on this machine; return {task name: changed}."""
        prepared, names = [], {}
        for number, task in enumerate(tasks):
            text = json.dumps({
                key: value for key, value in task.items()
                if key not in ("when", "tags", "become")
            }).replace("/opt/digitafrica", str(self.stage))
            task = json.loads(text)
            names[task["name"]] = task.setdefault("register", f"result_{number}")
            prepared.append(task)
        report = self.folder / "report.json"
        prepared.append({"ansible.builtin.copy": {
            "dest": str(report),
            "content": "{{ {%s} | to_json }}" % ", ".join(
                f"{json.dumps(name)}: {variable}.changed"
                for name, variable in names.items()
            ),
        }})
        playbook = self.folder / "play.yml"
        playbook.write_text(yaml.safe_dump([{
            "hosts": "localhost", "connection": "local",
            "gather_facts": False, "become": False,
            "vars": {
                "ansible_python_interpreter": "/usr/bin/python3",
                "digitafrica_deployment": {
                    "digitafrica_namespace": "my-workshop",
                    "tls_acme_email": "a@example.com",
                    "identity": {
                        "namespace": "my-identity", "admin_user": "admin",
                        "bootstrap_admin_password_file": str(self.folder / "secret"),
                    },
                },
                "oidc": {
                    "oidc_client_id": "hub",
                    "oidc_client_secret_file": str(self.folder / "secret"),
                },
                "workshop_notebook_runtime_profiles": {
                    "one": {"configmap_name": "one"},
                },
            },
            "tasks": prepared,
        }]))
        completed = subprocess.run(
            ["ansible-playbook", "-i", "localhost,", str(playbook)],
            text=True, capture_output=True, timeout=120, cwd=ROOT,
            env={
                **os.environ, "ANSIBLE_CONFIG": str(ROOT / "ansible.cfg"),
                "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}",
                "FAKE_RESULT": result, "FAKE_CALLS": str(self.folder / "calls"),
                **environment,
            },
        )
        self.assertEqual(
            completed.returncode, 0, completed.stdout + completed.stderr
        )
        return json.loads(report.read_text())

    def test_every_shell_task_says_when_it_changed_something(self):
        missing = {
            task["name"] for name in ("install.yml", "identity.yml")
            for task in load(name)
            if SHELL in task and "changed_when" not in task
            and "creates" not in task.get("args", {})
        }
        self.assertEqual(missing, HELM_UPGRADES)

    def test_kubectl_tasks_follow_what_kubectl_reports(self):
        names = {
            "Ensure namespace exists",
            "Create/update Cloud Computing SOA Module 2 asset ConfigMaps",
            "Create/update workshop assessment tools ConfigMap",
            "Create/update tutorial asset ConfigMaps",
            "Create or update JupyterHub OIDC Kubernetes Secret",
            "Create/update workshop runtime requirements ConfigMaps",
            "Create/update jhub-tls secret (self-signed)",
            "Create/update jhub-tls secret (provided cert)",
            "Apply Let's Encrypt ClusterIssuer",
            "Apply Traefik redirect-slash middleware for JupyterHub",
            "Ensure identity namespace exists",
            "Apply Let's Encrypt ClusterIssuer for managed identity",
            "Install provided Keycloak TLS Secret",
            "Create or reconcile Keycloak bootstrap administrator Secret",
            "Apply managed Keycloak and PostgreSQL resources",
        }
        waiting = "Wait for all JupyterHub deployments from release to finish rolling out"
        tasks = [
            task for name in ("install.yml", "identity.yml") for task in load(name)
            if task.get("name") in names | {waiting}
        ]
        self.assertEqual(len(tasks), len(names) + 1)
        for result in ("unchanged", "configured", "created"):
            with self.subTest(result=result):
                changed = self.run_tasks(tasks, result)
                self.assertFalse(changed.pop(waiting))
                self.assertEqual(
                    changed, dict.fromkeys(names, result != "unchanged")
                )

    def test_staged_files_are_reported_only_when_touched(self):
        tasks = {task.get("name"): task for task in load("install.yml")}
        cleanup = tasks["Remove runtime artefacts from staged Cloud Computing SOA Module 2 assets"]
        provenance = tasks["Generate tutorial asset provenance"]
        source = self.stage / "k8s-notebooks/cloud-computing-soa/module2/source"
        (source / "keys").mkdir(parents=True)
        (source / "keys/private.pem").write_text("x")
        (source / "old.pyc").write_text("x")
        (source / "app.py").write_text("x")
        script = provenance[SHELL]
        for folder, names in re.findall(r'"/opt/digitafrica/(\S+)": \((.*?)\n\s*\),', script, re.S):
            (self.stage / folder).mkdir(parents=True, exist_ok=True)
            for name in re.findall(r'"([^"]+)"', names):
                (self.stage / folder / name).write_text("content")
        both = [cleanup, provenance]
        first = self.run_tasks(both, "unchanged")
        self.assertEqual(set(first.values()), {True})
        self.assertEqual([path.name for path in source.iterdir()], ["app.py"])
        second = self.run_tasks(both, "unchanged")
        self.assertEqual(set(second.values()), {False})

    def test_uninstall_removes_only_the_configured_namespace(self):
        for result in ("deleted", "unchanged"):
            changed = self.run_tasks(load("uninstall.yml"), result)
            self.assertEqual(list(changed.values()), [result == "deleted"])
        self.assertEqual(
            (self.folder / "calls").read_text().splitlines(),
            ["kubectl delete namespace my-workshop --ignore-not-found"] * 2,
        )

    def test_uninstall_continues_when_the_cluster_does_not_answer(self):
        changed = self.run_tasks(load("uninstall.yml"), "deleted", FAKE_FAILURE="1")
        self.assertEqual(list(changed.values()), [False])

    def test_empty_date_is_removed_before_every_apply(self):
        for path in TASKS.glob("*.yml"):
            for line in path.read_text().splitlines():
                if "--dry-run=client -o yaml |" in line and not line.startswith("#"):
                    self.assertIn("'/^  creationTimestamp: null$/d'", line, path.name)

    def test_no_task_deletes_jupyterhub_by_label(self):
        for path in TASKS.glob("*.yml"):
            self.assertNotIn("-l app=jupyterhub", path.read_text(), path.name)


if __name__ == "__main__":
    unittest.main()
