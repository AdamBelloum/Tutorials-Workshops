"""The repository holds placeholders, not the addresses of real machines (H4)."""
import configparser
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Split, so that this file does not match itself.
LAB_NAMES = ("145.100." + "135.", "uva" + "light", "10.64." + "45.", "theblueprint" + "factory")


class NoLabAddressesTest(unittest.TestCase):
    def git(self, *args):
        return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)

    def test_tracked_files_name_no_lab_machine(self):
        patterns = [part for name in LAB_NAMES for part in ("-e", name)]
        result = self.git("grep", "-nIF", *patterns)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)

    def test_real_inventory_is_ignored_and_example_is_tracked(self):
        self.assertEqual(self.git("check-ignore", "-q", "inventories/prod/hosts.ini").returncode, 0)
        tracked = self.git("ls-files", "inventories/prod").stdout.split()
        self.assertIn("inventories/prod/hosts.ini.example", tracked)
        self.assertNotIn("inventories/prod/hosts.ini", tracked)

    def test_ansible_has_no_default_target_and_checks_host_keys(self):
        config = configparser.ConfigParser(interpolation=None)
        config.read(ROOT / "ansible.cfg")
        self.assertNotIn("inventory", config["defaults"])
        self.assertNotIn("host_key_checking", config["defaults"])
        self.assertIn("StrictHostKeyChecking=accept-new", config["ssh_connection"]["ssh_args"])

    def test_wizard_checks_the_address_that_ansible_uses(self):
        wizard = (ROOT / "scripts/admin/setup-wizard.sh").read_text()
        check = wizard.split("check_ssh_access() {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn('ip="$(resolve_ipv4 "$host")"', check)
        self.assertIn('"${SSH_USER}@${ip}" true', check)


if __name__ == "__main__":
    unittest.main()
