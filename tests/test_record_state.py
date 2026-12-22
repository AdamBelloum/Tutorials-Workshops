"""Recorded-state tests; machines, Kubernetes and Docker are fake."""
import base64
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/workshops/record-state.sh"
SPEC = importlib.util.spec_from_file_location(
    "record_state", ROOT / "scripts/workshops/lib/record_state.py"
)
recorder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recorder)


class FileTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_files_links_empty_folders_and_collapsed_software(self):
        (self.root / "a.txt").write_text("one")
        (self.root / "empty").mkdir()
        (self.root / "venv/lib").mkdir(parents=True)
        (self.root / "venv/lib/module.py").write_text("x")
        (self.root / "link").symlink_to("a.txt")
        listed = set(recorder.files(str(self.root)))
        self.assertEqual(listed, {
            f"file {self.root}/a.txt {recorder.checksum(self.root / 'a.txt')}",
            f"folder {self.root}/empty/ (empty)",
            f"folder {self.root}/venv/ (contents not listed)",
            f"link {self.root}/link -> a.txt",
        })

    def test_changed_content_changes_the_item(self):
        path = self.root / "a.txt"
        path.write_text("one")
        before = list(recorder.files(str(self.root)))
        path.write_text("two")
        self.assertNotEqual(before, list(recorder.files(str(self.root))))

    def test_secret_files_are_listed_by_name_only(self):
        (self.root / "password").write_text("hunter2")
        self.assertEqual(
            list(recorder.files(str(self.root), names_only=True)),
            [f"file {self.root}/password"],
        )

    def test_missing_folder_is_empty_but_unreadable_folder_is_an_error(self):
        self.assertEqual(list(recorder.files(str(self.root / "absent"))), [])
        with mock.patch.object(recorder.os, "scandir", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                list(recorder.files(str(self.root)))


class KubernetesTests(unittest.TestCase):
    ROWS = [
        "Pod digitafrica hub-1 ReplicaSet <none> <none>",
        "Pod digitafrica jupyter-group-01 <none> <none> <none>",
        "Secret digitafrica sh.helm.release.v1.jhub.v7 <none> helm.sh/release.v1 <none>",
        "Secret digitafrica spark-key <none> Opaque <none>",
        "PersistentVolume <none> pvc-123 <none> <none> claim-x",
        "ClusterRole <none> system:node <none> <none> <none>",
    ]

    def listing(self, rows=None):
        def run(*command):
            if "api-resources" in command:
                return ["pods", "events", "secrets", "nodes.metrics.k8s.io"]
            if "exec" in command:
                return ["admin", "group_01"]
            if "configmap" in command:
                return [json.dumps({"data": {"workshop_type": "none"}})]
            self.assertIn("pods,secrets", command)
            return self.ROWS if rows is None else rows
        with mock.patch.object(recorder, "run", run):
            return list(recorder.kubernetes("digitafrica"))

    def test_lists_stable_names(self):
        self.assertEqual(self.listing(), [
            "kubernetes Pod digitafrica/jupyter-group-01",
            "kubernetes HelmRelease digitafrica/jhub",
            "kubernetes Secret digitafrica/spark-key",
            "kubernetes PersistentVolume -/for claim-x",
            "workshop-state workshop_type=none",
            "workshop-state workshop_module=(absent)",
            "workshop-state mode=(absent)",
            "workshop-state solutions_released=(absent)",
            "workshop-state cleanup_status=(absent)",
            "jupyterhub-user admin",
            "jupyterhub-user group_01",
        ])

    def test_unexpected_output_is_an_error(self):
        with self.assertRaises(recorder.StateError):
            self.listing(["Pod only"])


class DockerTests(unittest.TestCase):
    def test_absent_docker_is_recorded_and_failing_docker_is_an_error(self):
        with mock.patch.object(recorder.shutil, "which", return_value=None):
            self.assertEqual(list(recorder.docker()), ["docker not installed"])
        with mock.patch.object(recorder.shutil, "which", return_value="docker"), \
                mock.patch.object(recorder, "run", side_effect=recorder.StateError):
            with self.assertRaises(recorder.StateError):
                list(recorder.docker())

    def test_main_reports_the_error_and_no_state(self):
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(
            recorder, "machine", side_effect=recorder.StateError("docker failed")
        ), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            self.assertEqual(recorder.main(["worker", "w1"]), 1)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("docker failed", errors.getvalue())


class ScriptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "repo"
        for name in (
            "scripts/workshops/record-state.sh", "scripts/lib/common.sh",
            "scripts/workshops/lib/record_state.py",
            "scripts/workshops/lib/workshop-context.sh",
        ):
            target = self.repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, target)
        for name in ("roles", "playbooks", "data/partitions", "secrets"):
            (self.repo / name).mkdir(parents=True)
        (self.repo / "secrets/password").write_text("hunter2")
        (self.repo / "README.md").write_text("x")
        for name in ("tier1.yml", "tier2.yml"):
            (self.repo / "playbooks" / name).write_text("---\n")
        (self.repo / "hosts.ini").write_text("[c]\nserver\n[w]\nworker-1\nworker-2\n")
        (self.repo / "scripts/workshops/workshop-release.env").write_text(
            "WORKSHOP_INVENTORY=hosts.ini\nWORKSHOP_CONTROL_PLANE_GROUP=c\n"
            "WORKSHOP_WORKER_GROUP=w\n"
            "WORKSHOP_DEPLOYMENT_PLAYBOOK=playbooks/tier2.yml\n"
        )
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "x"], check=True)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.tool("ansible-inventory", "echo '" + json.dumps({
            "c": {"hosts": ["server"]}, "w": {"hosts": ["worker-1", "worker-2"]},
        }) + "'")
        self.tool("ansible-playbook", "exit 0")
        item = base64.b64encode(b"HOST | docker not installed\n").decode()
        self.tool("ansible", (
            'host="$3"\n[[ "$host" != "${FAIL_HOST:-}" ]] || { echo unreachable >&2; exit 4; }\n'
            '[[ "$host" != "${SILENT_HOST:-}" ]] || exit 0\n'
            'echo "$host | CHANGED | rc=0 >>"\n'
            f'text="$(echo {item} | base64 -d | sed "s/HOST/$host/" | base64 -w0)"\n'
            'echo "RECORDED-STATE:$text:END"'
        ))
        self.output = self.root / "before.txt"

    def tool(self, name, body):
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + body + "\n")
        path.chmod(0o755)

    def run_script(self, *arguments, **environment):
        env = {
            key: value for key, value in os.environ.items()
            if not key.startswith(("DIGITAFRICA_", "WORKSHOP_"))
        }
        env.update(
            environment, HOME=str(self.root / "home"),
            PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
        )
        env.pop("XDG_STATE_HOME", None)
        return subprocess.run(
            [str(self.repo / "scripts/workshops/record-state.sh"),
             *map(str, arguments)],
            env=env, capture_output=True, text=True, timeout=60,
        )

    def test_records_every_machine_without_secret_contents(self):
        result = self.run_script(self.output)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = self.output.read_text()
        for host in ("server", "worker-1", "worker-2"):
            self.assertIn(f"{host} | docker not installed", text)
        self.assertIn(f"organiser | folder {self.repo}/data/partitions/ (empty)", text)
        self.assertIn(f"organiser | file {self.repo}/secrets/password\n", text)
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)

    def test_no_record_when_a_machine_fails_or_answers_nothing(self):
        for environment in ({"FAIL_HOST": "worker-2"}, {"SILENT_HOST": "worker-1"}):
            with self.subTest(environment=environment):
                result = self.run_script(self.output, **environment)
                self.assertEqual(result.returncode, 2, result.stdout)
                host = next(iter(environment.values()))
                self.assertIn(
                    f"{host} could not be recorded; no record was written",
                    result.stderr,
                )
                self.assertEqual(list(self.root.glob("before.txt*")), [])

    def test_existing_record_is_not_overwritten(self):
        self.output.write_text("keep")
        self.assertEqual(self.run_script(self.output).returncode, 2)
        self.assertEqual(self.output.read_text(), "keep")

    def test_compare(self):
        before, after = self.root / "a", self.root / "b"
        before.write_text("# Recorded state\n# Date: 1\nx | one\nx | two\n")
        after.write_text("# Recorded state\n# Date: 2\nx | two\nx | three\n")
        same = self.run_script("--compare", before, before)
        self.assertEqual((same.returncode, same.stdout), (0, "No differences.\n"))
        changed = self.run_script("--compare", before, after)
        self.assertEqual(changed.returncode, 1)
        self.assertEqual(changed.stdout, "- x | one\n+ x | three\n")
        after.write_text("not a record\n")
        self.assertEqual(self.run_script("--compare", before, after).returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
