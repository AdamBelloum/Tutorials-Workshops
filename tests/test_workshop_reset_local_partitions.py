"""Offline local FL cleanup wiring and real-helper safety tests."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FL = ROOT / "scripts/workshops/federated-learning"
HELPER = FL / "reset_fl_partitions.py"


class DataResetTests(unittest.TestCase):
    """reset-federated-learning-workshop.sh --data-only, with fake helpers."""

    LOGS = ("edge-ai-workshop-wizard-20261222T224334.log",
            "edge-ai-workshop-wizard-20261222T230203.log")
    OTHER_FILES = ("edge-ai-workshop-wizard-notes.log", "other.log",
                   "folder/edge-ai-workshop-wizard-20261222T224334.log")

    def run_reset(self, worker_status=0, local_status=0):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        for folder in ("scripts/workshops/federated-learning",
                       "scripts/workshops/lib", "playbooks", "bin", "tmp/folder"):
            (base / folder).mkdir(parents=True)
        self.tmp = base / "tmp"
        for file in (self.LOGS + self.OTHER_FILES):
            (self.tmp / file).write_text("text")
        name = "reset-federated-learning-workshop.sh"
        script = base / "scripts/workshops/federated-learning" / name
        shutil.copy2(FL / name, script)
        (base / "scripts/workshops/lib/workshop-context.sh").write_text(
            "load_workshop_context() {\n"
            f"  WORKSHOP_CONTEXT_REPOSITORY_ROOT='{base}'\n"
            "  DIGITAFRICA_INVENTORY=mock-inventory\n"
            "  DIGITAFRICA_DEPLOYMENT_WORKER_GROUP=mock-workers\n"
            "}\n")
        (base / "playbooks/reset-fl-worker-data.yml").write_text("---\n")
        log = base / "calls.log"
        ansible = base / "bin/ansible-playbook"
        ansible.write_text(
            f'#!/bin/sh\necho "WORKERS $*" >> "{log}"\nexit {worker_status}\n')
        ansible.chmod(0o700)
        if local_status is not None:
            (script.parent / HELPER.name).write_text(
                "import sys\n"
                f"open({str(log)!r}, 'a').write('LOCAL ' + ' '.join(sys.argv[1:]) + '\\n')\n"
                f"sys.exit({local_status})\n")
        result = subprocess.run(
            ["bash", str(script), "--data-only"], capture_output=True, text=True,
            timeout=10, env=dict(
                os.environ, TMPDIR=str(self.tmp),
                PATH=f"{base / 'bin'}{os.pathsep}{os.environ['PATH']}"))
        calls = log.read_text().replace(str(base), "BASE").splitlines() if log.exists() else []
        return result, calls

    def test_workers_are_cleaned_before_the_local_partitions(self):
        result, calls = self.run_reset()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [
            "WORKERS -i mock-inventory BASE/playbooks/reset-fl-worker-data.yml "
            "-e fl_reset_worker_group=mock-workers",
            "LOCAL --repository-root BASE",
        ])

    def test_only_the_readiness_logs_are_removed(self):
        result, _ = self.run_reset()
        self.assertEqual(result.returncode, 0, result.stderr)
        for file in self.LOGS:
            self.assertFalse((self.tmp / file).exists(), file)
        for file in self.OTHER_FILES:
            self.assertTrue((self.tmp / file).exists(), file)

    def test_readiness_check_writes_the_log_name_that_the_reset_removes(self):
        checker = (FL / "check-workshop-readiness.sh").read_text()
        self.assertIn(
            'LOG_FILE="${TMPDIR:-/tmp}/edge-ai-workshop-wizard-$(date +%Y%m%dT%H%M%S).log"',
            checker)

    def test_worker_failure_prevents_local_cleanup(self):
        result, calls = self.run_reset(worker_status=8)
        self.assertEqual(result.returncode, 8)
        self.assertEqual(len(calls), 1)
        self.assertIn("cleanup remains unverified", result.stderr)

    def test_local_failure_propagates(self):
        result, calls = self.run_reset(local_status=17)
        self.assertEqual(result.returncode, 17)
        self.assertEqual(len(calls), 2)
        self.assertIn("cleanup remains unverified", result.stderr)

    def test_missing_local_helper_blocks_all_removal(self):
        result, calls = self.run_reset(local_status=None)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])
        self.assertIn("Missing FL partition cleanup helper", result.stderr)


class LocalPartitionHelperTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.source = self.root / "data/source/train.csv"
        self.source.parent.mkdir(parents=True)
        self.original = b"image,label\na,0\nb,1\n"
        self.source.write_bytes(self.original)
        self.partitions = self.root / "data/partitions"
        self.partitions.mkdir()
        self.group = self.partitions / "group_01"
        self.group.mkdir()
        (self.group / "train.csv").write_bytes(self.original)
        (self.partitions / "partition-manifest.json").write_text("{}")

    def run_helper(self):
        return subprocess.run(
            [sys.executable, str(HELPER), "--repository-root", str(self.root)],
            capture_output=True, text=True, timeout=10,
        )

    def assert_refused_without_deletion(self):
        result = self.run_helper()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cleanup refused", result.stderr)
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertTrue((self.group / "train.csv").exists())
        self.assertTrue((self.partitions / "partition-manifest.json").exists())

    def test_cleanup_preserves_source_and_unrelated_assets_and_is_idempotent(self):
        legacy = self.partitions / "Group_02"
        legacy.mkdir()
        (legacy / "train.csv").write_bytes(self.original)
        unrelated = self.root / "data/keep-me.txt"
        unrelated.write_text("preserve")
        app = self.root / "workshop_assets/federated-learning/runtime/client/client.py"
        app.parent.mkdir(parents=True)
        app.write_text("preserve application")
        for attempt in range(2):
            with self.subTest(attempt=attempt):
                result = self.run_helper()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(list(self.partitions.iterdir()), [])
                self.assertEqual(self.source.read_bytes(), self.original)
                self.assertEqual(unrelated.read_text(), "preserve")
                self.assertEqual(app.read_text(), "preserve application")

    def test_absent_partition_directory_succeeds(self):
        shutil.rmtree(self.partitions)
        result = self.run_helper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.partitions.exists())
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_unexpected_artifact_refused_before_any_deletion(self):
        unexpected = self.partitions / "keep-me.txt"
        unexpected.write_text("preserve")
        self.assert_refused_without_deletion()
        self.assertEqual(unexpected.read_text(), "preserve")

    def test_symlinked_group_refused_before_any_deletion(self):
        (self.partitions / "group_02").symlink_to(
            self.source.parent, target_is_directory=True
        )
        self.assert_refused_without_deletion()

    def test_symlinked_partition_root_refused(self):
        actual = self.root / "preserved-partitions"
        self.partitions.rename(actual)
        self.partitions.symlink_to(actual, target_is_directory=True)
        self.assert_refused_without_deletion()

    def test_non_directory_group_refused_before_any_deletion(self):
        (self.partitions / "group_02").write_text("preserve")
        self.assert_refused_without_deletion()

    def test_missing_source_refused_without_partition_deletion(self):
        self.source.unlink()
        result = self.run_helper()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("canonical source is missing", result.stderr)
        self.assertTrue((self.group / "train.csv").exists())
        self.assertTrue((self.partitions / "partition-manifest.json").exists())

    def test_nothing_to_remove_without_source_or_partitions(self):
        # FL was never prepared on this machine: no source and no partitions.
        self.source.unlink()
        shutil.rmtree(self.partitions)
        for state in ("no partition folder", "empty partition folder", "no data folder"):
            with self.subTest(state=state):
                if state == "empty partition folder":
                    self.partitions.mkdir()
                elif state == "no data folder":
                    shutil.rmtree(self.root / "data")
                result = self.run_helper()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("nothing to remove", result.stdout)

    def test_symlinked_source_refused_without_partition_deletion(self):
        actual = self.root / "preserved-source.csv"
        self.source.rename(actual)
        self.source.symlink_to(actual)
        self.assert_refused_without_deletion()
        self.assertEqual(actual.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
