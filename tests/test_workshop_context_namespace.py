"""load_workshop_context provides the namespace to helpers that run on their own."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTEXT = ROOT / "scripts/workshops/lib/workshop-context.sh"
COMMON = ROOT / "scripts/lib/common.sh"
LOAD_CONTEXT = f'source "{CONTEXT}"; load_workshop_context; '
LOAD_COMMON = f'source "{COMMON}"; '
# Read it in a child process, so the test also proves that it is exported.
SHOW = "bash -c 'printf %s \"$DIGITAFRICA_NAMESPACE\"'"


class WorkshopContextNamespaceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        inventory = Path(temporary.name) / "hosts.ini"
        inventory.write_text("[server]\nserver-1\n[workers]\nworker-1\n")
        self.record = Path(temporary.name) / "workshop-release.env"
        self.record.write_text(
            f"WORKSHOP_INVENTORY={inventory}\n"
            "WORKSHOP_CONTROL_PLANE_GROUP=server\n"
            "WORKSHOP_WORKER_GROUP=workers\n"
            "WORKSHOP_DEPLOYMENT_PLAYBOOK=playbooks/teardown-big-data-spark-runtime.yml\n"
        )

    def namespace(self, script, value=None):
        environment = {k: v for k, v in os.environ.items()
                       if not k.startswith(("DIGITAFRICA_", "WORKSHOP_"))}
        environment["WORKSHOP_RELEASE_RECORD"] = str(self.record)
        if value is not None:
            environment["DIGITAFRICA_NAMESPACE"] = value
        result = subprocess.run(
            ["bash", "-c", "set -euo pipefail; " + script + SHOW],
            env=environment, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_default_when_unset_or_empty(self):
        for value in (None, ""):
            with self.subTest(value=value):
                self.assertEqual(self.namespace(LOAD_CONTEXT, value), "digitafrica")

    def test_existing_value_is_kept(self):
        self.assertEqual(self.namespace(LOAD_CONTEXT, "other"), "other")

    def test_common_loaded_afterwards_agrees(self):
        for value, expected in ((None, "digitafrica"), ("other", "other")):
            with self.subTest(value=value):
                self.assertEqual(
                    self.namespace(LOAD_CONTEXT + LOAD_COMMON, value), expected)


if __name__ == "__main__":
    unittest.main()
