"""The FL reset stops the Flower server and removes the organiser's parameters."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "/etc/systemd/system/fl-workshop-server.service.d"


class FlowerResetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        for folder in ("scripts/workshops/federated-learning",
                       "scripts/workshops/lib", "scripts/lib", "bin"):
            (self.base / folder).mkdir(parents=True)
        self.folder = self.base / "service.d"
        self.folder.mkdir()
        self.settings = self.folder / "20-organizer-runtime.conf"
        self.settings.write_text("[Service]\n")
        # The real script, with only the systemd folder moved to a test folder.
        source = (ROOT / "scripts/workshops/federated-learning"
                  / "manage-flower-server.sh").read_text()
        self.assertIn(FOLDER, source)
        self.script = (self.base / "scripts/workshops/federated-learning"
                       / "manage-flower-server.sh")
        self.script.write_text(source.replace(FOLDER, str(self.folder)))
        (self.base / "scripts/workshops/lib/workshop-context.sh").write_text(
            "load_workshop_context() { :; }\n")
        (self.base / "scripts/lib/common.sh").write_text(
            'run_deployment_remote() { bash -c "$1"; }\n')
        self.log = self.base / "systemctl.log"
        systemctl = self.base / "bin/systemctl"
        systemctl.write_text(
            f'#!/bin/sh\necho "$*" >> "{self.log}"\n'
            '[ "$1" != is-active ] || exit "$MOCK_ACTIVE"\n')
        systemctl.chmod(0o700)
        listeners = self.base / "bin/ss"
        listeners.write_text("#!/bin/sh\n")
        listeners.chmod(0o700)

    def run_manager(self, action, active=False):
        environment = dict(
            os.environ, MOCK_ACTIVE="0" if active else "3",
            PATH=f"{self.base / 'bin'}{os.pathsep}{os.environ['PATH']}")
        return subprocess.run(["bash", str(self.script), action], env=environment,
                              capture_output=True, text=True, timeout=10)

    def test_reset_stops_then_removes_parameters_and_is_repeatable(self):
        for _ in range(2):
            result = self.run_manager("reset")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(self.folder.exists())
        calls = self.log.read_text().splitlines()
        self.assertLess(calls.index("stop fl-workshop-server.service"),
                        calls.index("daemon-reload"))

    def test_other_service_settings_are_kept(self):
        other = self.folder / "10-other.conf"
        other.write_text("keep")
        self.assertEqual(self.run_manager("reset").returncode, 0)
        self.assertFalse(self.settings.exists())
        self.assertEqual(other.read_text(), "keep")

    def test_parameters_are_kept_when_the_server_does_not_stop(self):
        self.assertNotEqual(self.run_manager("reset", active=True).returncode, 0)
        self.assertTrue(self.settings.exists())

    def test_stop_keeps_the_parameters(self):
        self.assertEqual(self.run_manager("stop").returncode, 0)
        self.assertTrue(self.settings.exists())


if __name__ == "__main__":
    unittest.main()
