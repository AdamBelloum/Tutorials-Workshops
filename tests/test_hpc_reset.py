"""HPC reset: the entry point (fake Ansible) and the real playbook on local folders."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLAYBOOK = ROOT / "playbooks/reset-hpc-staging.yml"
MODULES = ("openmp-01-basics", "mpi-01-basics")


class EntrypointTests(unittest.TestCase):
    def invoke(self, arguments, status=0, workers="workers"):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        for folder in ("scripts/workshops/hpc", "scripts/workshops/lib", "bin"):
            (base / folder).mkdir(parents=True)
        script = base / "scripts/workshops/hpc/reset-workshop.sh"
        shutil.copy2(ROOT / "scripts/workshops/hpc/reset-workshop.sh", script)
        (base / "scripts/workshops/lib/workshop-context.sh").write_text(
            "load_workshop_context() {\n"
            "  WORKSHOP_CONTEXT_REPOSITORY_ROOT=/repository\n"
            "  DIGITAFRICA_INVENTORY=/inventory\n"
            "  DIGITAFRICA_DEPLOYMENT_GROUP=central\n"
            f"  DIGITAFRICA_DEPLOYMENT_WORKER_GROUP='{workers}'\n"
            "}\n")
        log = base / "calls.log"
        ansible = base / "bin/ansible-playbook"
        ansible.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexit {status}\n')
        ansible.chmod(0o700)
        environment = dict(os.environ,
                           PATH=f"{base / 'bin'}{os.pathsep}{os.environ['PATH']}")
        for name in ("BASH_ENV", "ENV"):
            environment.pop(name, None)
        result = subprocess.run(["bash", str(script), *arguments], env=environment,
                                capture_output=True, text=True, timeout=10)
        return result, log.read_text().splitlines() if log.exists() else []

    def test_both_modules_clean_the_control_plane_and_the_workers(self):
        for module in MODULES:
            with self.subTest(module=module):
                result, calls = self.invoke(["--runtime-only", "--module", module])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls, [
                    "-i /inventory /repository/playbooks/reset-hpc-staging.yml "
                    "-e hpc_reset_hosts=central:workers"])
                self.assertIn("HPC cleanup verified", result.stdout)

    def test_failure_propagates(self):
        result, _ = self.invoke(["--runtime-only", "--module", MODULES[0]], status=17)
        self.assertEqual(result.returncode, 17)
        self.assertNotIn("cleanup verified", result.stdout)

    def test_broad_or_unsafe_groups_are_refused(self):
        for workers in ("all", "ungrouped", "workers:all", ""):
            with self.subTest(workers=workers):
                result, calls = self.invoke(
                    ["--runtime-only", "--module", MODULES[0]], workers=workers)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(calls, [])

    def test_help_and_invalid_arguments_do_nothing(self):
        for arguments in (["--help"], ["-h"], [], ["--runtime-only"],
                          ["--runtime-only", "--module", "mpi"],
                          ["--runtime-only", "--module", MODULES[0], "--extra"]):
            with self.subTest(arguments=arguments):
                result, calls = self.invoke(arguments)
                self.assertEqual(result.returncode,
                                 0 if arguments in (["--help"], ["-h"]) else 2)
                self.assertEqual(calls, [])


class PlaybookContractTests(unittest.TestCase):
    def test_folders_match_what_preparation_creates(self):
        play, = yaml.safe_load(PLAYBOOK.read_text())
        created = [
            yaml.safe_load((ROOT / f"roles/{role}/defaults/main.yml").read_text())[name]
            for role, name in (("hpc_workspace", "hpc_workspace_host_path"),
                               ("hpc_runtime", "hpc_runtime_host_path"))]
        self.assertEqual(play["vars"]["hpc_reset_folders"], created)
        self.assertIs(play["any_errors_fatal"], True)


@unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible is required")
class PlaybookTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.folders = [self.root / "hpc", self.root / "hpc-runtime"]
        self.other = self.root / "hpc-other"
        for folder in (*self.folders, self.other):
            (folder / "inner").mkdir(parents=True)
            (folder / "inner/file").write_text("changed after staging")

    def run_playbook(self, **extra):
        variables = {
            "hpc_reset_hosts": "localhost", "ansible_become": False,
            "ansible_python_interpreter": sys.executable,
            "hpc_reset_folders": [str(folder) for folder in self.folders], **extra}
        return subprocess.run(
            ["ansible-playbook", "-i", "localhost,", "-c", "local", str(PLAYBOOK),
             "-e", json.dumps(variables)],
            env=dict(os.environ, ANSIBLE_LOCAL_TEMP=str(self.root / "tmp"),
                     ANSIBLE_REMOTE_TEMP=str(self.root / "tmp")),
            cwd=self.root, capture_output=True, text=True, timeout=60)

    def assert_refused(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cleanup refused", result.stdout)
        # Nothing is removed, not even the folder that passed its checks.
        self.assertTrue((self.folders[0] / "inner/file").exists())

    def test_removes_only_the_two_folders_and_is_repeatable(self):
        for expected in ("changed=1", "changed=0"):
            result = self.run_playbook()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(expected, result.stdout)
            self.assertFalse(any(folder.exists() for folder in self.folders))
            self.assertTrue((self.other / "inner/file").exists())
            # The checks do not print the full results of earlier tasks.
            self.assertNotIn("invocation", result.stdout)

    def test_symlink_is_refused(self):
        shutil.rmtree(self.folders[1])
        self.folders[1].symlink_to(self.other)
        self.assert_refused(self.run_playbook())
        self.assertTrue((self.other / "inner/file").exists())

    def test_file_is_refused(self):
        shutil.rmtree(self.folders[1])
        self.folders[1].write_text("x")
        self.assert_refused(self.run_playbook())

    def test_moved_folder_is_refused(self):
        self.assert_refused(self.run_playbook(hpc_workspace_host_path="/opt/elsewhere"))


if __name__ == "__main__":
    unittest.main()
