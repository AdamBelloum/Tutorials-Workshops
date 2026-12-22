"""The Spark reset removes only the folders left by switches to Livy."""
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
PLAYBOOK = ROOT / "playbooks/teardown-big-data-spark-runtime.yml"
VERIFIED = "Require verified absence of managed Spark runtime resources"
TASKS = [
    "Find the folders left by earlier switches to Livy",
    "Remove the folders left by earlier switches to Livy",
]


def reset_tasks():
    play = yaml.safe_load(PLAYBOOK.read_text())[0]
    return next(task["block"] for task in play["tasks"] if "block" in task)


class LivyLeftoverTests(unittest.TestCase):
    def test_removal_comes_after_verified_cleanup(self):
        names = [task["name"] for task in reset_tasks()]
        self.assertEqual(names[-3:], [VERIFIED, *TASKS])

    @unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible is required")
    def test_only_livy_folders_are_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            lib = root / "lib"
            remove = ["digitafrica-livy-stage-a1_b", "digitafrica-livy-stage-x",
                      "digitafrica-spark-livy-transition"]
            keep = ["digitafrica-spark-teardown", "digitafrica-spark-recovery-1",
                    "digitafrica-spark-livy-transition-other", "docker",
                    "old-digitafrica-livy-stage-x"]
            for name in remove + keep:
                (lib / name / "inner").mkdir(parents=True)
                (lib / name / "inner/file").write_text("x")
            # A link with a matching name is not followed or removed.
            (lib / "digitafrica-livy-stage-link").symlink_to(lib / "docker")

            tasks = [task for task in reset_tasks() if task["name"] in TASKS]
            self.assertEqual(tasks[0]["ansible.builtin.find"]["paths"], "/var/lib")
            tasks[0]["ansible.builtin.find"]["paths"] = str(lib)
            playbook = root / "play.json"
            playbook.write_text(json.dumps([{
                "hosts": "localhost", "gather_facts": False, "tasks": tasks,
                "vars": {"ansible_python_interpreter": sys.executable},
            }]))
            environment = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(root / "tmp"),
                               ANSIBLE_REMOTE_TEMP=str(root / "tmp"))
            for expected in ("changed=1", "changed=0"):  # The second run is a no-op.
                result = subprocess.run(
                    ["ansible-playbook", "-i", "localhost,", "-c", "local",
                     str(playbook)],
                    env=environment, cwd=root, capture_output=True, text=True,
                    timeout=60,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(expected, result.stdout)
                self.assertEqual(
                    sorted(path.name for path in lib.iterdir()),
                    sorted(keep + ["digitafrica-livy-stage-link"]))
                self.assertTrue((lib / "docker/inner/file").exists())


if __name__ == "__main__":
    unittest.main()
