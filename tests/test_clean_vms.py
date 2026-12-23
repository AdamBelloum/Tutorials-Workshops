"""clean-vms.sh safeguards. A fake ansible records calls; nothing is cleaned."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/admin/clean-vms.sh"
MENU = ROOT / "scripts/admin/admin-main.sh"
TARGETS = "tier2_server:tier2_agents"


class CleanVmsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.inventory = self.folder / "inventories/workshop/tier2/hosts.ini"
        self.inventory.parent.mkdir(parents=True)
        self.inventory.write_text("[tier2_server]\nserver\n")
        self.calls = self.folder / "calls"
        fake = self.folder / "bin/ansible"
        fake.parent.mkdir()
        fake.write_text(f"""#!/usr/bin/env bash
if [[ "$*" == *--list-hosts* ]]; then
  [[ "$1" != broken ]] || exit 4
  [[ "$1" != nothing ]] || {{ echo '  hosts (0):'; exit 0; }}
  printf '  hosts (2):\\n    server\\n    worker-1\\n'
  exit 0
fi
printf '%s\\n' "$*" >>'{self.calls}'
exit "${{FAKE_STATUS:-0}}"
""")
        fake.chmod(0o755)
        self.environment = {
            **os.environ, "PATH": f"{fake.parent}:{os.environ['PATH']}",
        }

    def clean(self, *arguments, answer=""):
        return subprocess.run(
            ["bash", str(SCRIPT), "--inventory", str(self.inventory), *arguments],
            input=answer, text=True, capture_output=True,
            env=self.environment, timeout=20,
        )

    def cleaned(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_refused_without_a_usable_selection(self):
        for arguments in (
            (), ("--limit",), ("--limit", ""), ("--limit", "--dry-run"),
            ("--limit", "nothing"), ("--limit", "broken"),
            ("--limit", "server", "--yes"),
        ):
            with self.subTest(arguments=arguments):
                result = self.clean(*arguments, answer="CLEAN-VMS\nPURGE-VM-RUNTIME\n")
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("ERROR:", result.stderr)
                self.assertEqual(self.cleaned(), [])

    def test_wrong_or_missing_confirmation_removes_nothing(self):
        for purge, answers in (
            ((), ("", "y\n", "PURGE-VM-RUNTIME\n")),
            (("--purge-runtime",), ("", "yes\n", "CLEAN-VMS\n")),
        ):
            for answer in answers:
                with self.subTest(purge=purge, answer=answer):
                    result = self.clean("--limit", TARGETS, *purge, answer=answer)
                    self.assertEqual(result.returncode, 3, result.stderr)
                    self.assertIn("  server\n  worker-1\n", result.stdout)
                    self.assertEqual(self.cleaned(), [])

    def test_confirmed_cleanup_uses_exactly_the_listed_machines(self):
        for purge, phrase in (((), "CLEAN-VMS"), (("--purge-runtime",), "PURGE-VM-RUNTIME")):
            with self.subTest(phrase=phrase):
                self.calls.unlink(missing_ok=True)
                result = self.clean("--limit", TARGETS, *purge, answer=f"{phrase}\n")
                self.assertEqual(result.returncode, 0, result.stderr)
                (call,) = self.cleaned()
                self.assertTrue(call.startswith("server,worker-1 -i "), call)
                self.assertIn(
                    f"--remote-cleanup false {str(bool(purge)).lower()} ", call
                )

    def test_dry_run_needs_no_confirmation(self):
        result = self.clean("--limit", TARGETS, "--purge-runtime", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        (call,) = self.cleaned()
        self.assertIn("--remote-cleanup true true ", call)

    def menu(self, answer, **options):
        function = re.search(
            r"^clean_vms_for_fresh_deployment\(\) \{.*?^\}$",
            MENU.read_text(), re.M | re.S,
        ).group(0)
        script = f"""
set -Eeuo pipefail
REPO_ROOT='{self.folder}' CLEAN_VMS='{SCRIPT}'
info() {{ echo "[INFO] $*"; }}
die() {{ echo "$*" >&2; exit 1; }}
require_executable() {{ [[ -x "$1" ]]; }}
choose_tier() {{ echo tier2; }}
{function}
clean_vms_for_fresh_deployment
"""
        return subprocess.run(
            ["bash", "-c", script], input=answer, text=True, capture_output=True,
            env={**self.environment, **options}, timeout=20,
        )

    def test_menu_does_a_dry_run_and_asks_once(self):
        result = self.menu("PURGE-VM-RUNTIME\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        dry, real = self.cleaned()
        self.assertIn("--remote-cleanup true true ", dry)
        self.assertIn("--remote-cleanup false true ", real)
        self.assertIn(f"Limit: {TARGETS}\n", result.stdout)
        self.assertIn("VM cleanup completed", result.stdout)

    def test_menu_without_confirmation_only_does_the_dry_run(self):
        result = self.menu("no\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.cleaned()), 1)
        self.assertIn("no destructive action", result.stdout)
        self.assertNotIn("completed", result.stdout)

    def test_failed_cleanup_is_never_reported_as_not_confirmed(self):
        self.environment["FAKE_STATUS"] = "3"
        result = self.clean("--limit", "server", answer="CLEAN-VMS\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("did not finish on every machine", result.stderr)

    def test_menu_stops_when_the_dry_run_fails(self):
        result = self.menu("PURGE-VM-RUNTIME\n", FAKE_STATUS="2")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.cleaned()), 1)


if __name__ == "__main__":
    unittest.main()
