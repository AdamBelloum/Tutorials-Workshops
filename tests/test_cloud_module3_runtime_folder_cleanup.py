"""The Module 3 reset leaves no empty folders on a worker.

Runs the real worker script in a temporary folder with a stub for docker.
"""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "scripts/workshops/cloud-computing-soa/module3-runtime.sh"
REAL_ROOT = "/var/lib/digitafrica/module3-runtime"


class RuntimeFolderCleanupTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.lib = self.base / "lib"  # stands for /var/lib
        self.parent = self.lib / "digitafrica"
        self.root = self.parent / "module3-runtime"
        self.root.mkdir(parents=True)
        self.bin = self.base / "bin"
        self.bin.mkdir()
        docker = self.bin / "docker"
        docker.write_text("#!/bin/sh\nexit 0\n")  # nothing left in Docker
        docker.chmod(0o755)

    def provision(self, group):
        folder = self.root / group
        (folder / "containerization").mkdir(parents=True)
        (folder / ".module3-runtime-owner").write_text(
            "module=cloud-computing-soa-module3\n"
            f"group={group}\ninventory_alias=worker-1\n"
            f"compose_project=m3-containerization-{group}\n"
            f"runtime_path={folder}\n")
        return folder

    def run_worker(self, operation):
        script = subprocess.run(
            ["bash", "-c",
             f'source "{RUNTIME}" && cloud_module3_runtime_build_remote_script '
             f'{operation} group_01 worker-1 ""'],
            capture_output=True, text=True, check=True, timeout=30).stdout
        self.assertIn(REAL_ROOT, script)
        script = script.replace(REAL_ROOT, str(self.root))
        self.assertNotIn("/var/lib/", script)
        result = subprocess.run(
            ["bash", "-c", script], capture_output=True, text=True, timeout=30,
            env={**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}"})
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_reset_removes_the_group_folder_and_the_empty_folders_above(self):
        self.provision("group_01")
        self.assertIn("RESET_OK group=group_01", self.run_worker("reset"))
        self.assertEqual(list(self.lib.iterdir()), [])

    def test_reset_removes_empty_folders_left_by_an_earlier_reset(self):
        self.assertIn("NOT_PROVISIONED", self.run_worker("reset"))
        self.assertEqual(list(self.lib.iterdir()), [])

    def test_reset_removes_the_upper_folder_when_only_that_one_is_left(self):
        self.root.rmdir()
        self.assertIn("NOT_PROVISIONED", self.run_worker("reset"))
        self.assertEqual(list(self.lib.iterdir()), [])

    def test_reset_without_any_folder_succeeds(self):
        self.root.rmdir()
        self.parent.rmdir()
        self.assertIn("NOT_PROVISIONED", self.run_worker("reset"))
        self.assertTrue(self.lib.is_dir())

    def test_reset_keeps_the_upper_folder_when_it_holds_something_else(self):
        self.provision("group_01")
        other = self.parent / "other"
        other.write_text("keep")
        self.assertIn("RESET_OK", self.run_worker("reset"))
        self.assertFalse(self.root.exists())
        self.assertEqual(other.read_text(), "keep")

    def test_reset_keeps_the_folder_of_another_group(self):
        self.provision("group_01")
        other = self.provision("group_02")
        self.assertIn("RESET_OK", self.run_worker("reset"))
        self.assertTrue((other / ".module3-runtime-owner").is_file())
        self.assertFalse((self.root / "group_01").exists())

    def test_preview_removes_nothing(self):
        self.assertIn("NOT_PROVISIONED", self.run_worker("reset-plan"))
        self.assertTrue(self.root.is_dir())


if __name__ == "__main__":
    unittest.main()
