"""Create badge uses every row of the summary and issues nothing without a yes.

The badge service is replaced by a stand-in: no network, no credits.
"""
import csv
import os
from pathlib import Path
import pty
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["participant", "participant_name", "participant_email", "assessment_stem",
          "status", "outcome"]
CONTEXT = 'load_workshop_context() { WORKSHOP_CONTEXT_REPOSITORY_ROOT="%s"; }\n'
# Writes down how it was called; stands in for the real badge client.
ISSUER = "import os, sys\nopen(os.environ['CALLS'], 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"


class CreateBadgesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        root = self.base / "repository"
        tools = root / "scripts/workshops/assessment"
        tools.mkdir(parents=True)
        for name in ("create-badges.sh", "export_badge_list.py"):
            shutil.copy(ROOT / "scripts/workshops/assessment" / name, tools)
        (tools.parent / "lib").mkdir()
        (tools.parent / "lib/workshop-context.sh").write_text(CONTEXT % root)
        issuer = root / "ninja-badge-client/ninja_badge_issuer"
        issuer.mkdir(parents=True)
        (issuer / "__init__.py").write_text("")
        (issuer / "__main__.py").write_text(ISSUER)
        self.script = tools / "create-badges.sh"
        self.calls = self.base / "calls.txt"
        self.summary = self.base / "summary.csv"

    def write_summary(self, *rows):
        with self.summary.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(FIELDS)
            for name, status, outcome in rows:
                writer.writerow(["group_01", "Test Person " + name, name + "@example.org",
                                 "group_01_x_" + name, status, outcome])

    def run_script(self, *answers):
        controller, terminal = pty.openpty()
        environment = dict(os.environ, NINJA_BADGE_API_KEY="not-a-key", CALLS=str(self.calls),
                           PATH=str(Path(sys.executable).parent) + ":" + os.environ["PATH"])
        environment.pop("NINJA_BADGE_CONFIG", None)
        try:
            os.write(controller, "".join(a + "\n" for a in answers).encode())
            return subprocess.run(["bash", str(self.script)], stdin=terminal,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, env=environment, timeout=30)
        finally:
            os.close(controller)
            os.close(terminal)

    def test_every_row_is_used_and_no_answer_issues_nothing(self):
        self.write_summary(("one", "COMPLETE", "PASS"), ("two", "COMPLETE", "NO PASS"))
        # summary, workshop name, date, grades verified, no email, do not issue
        result = self.run_script(str(self.summary), "Demo", "", "y", "n", "n")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("Badge list: 2 participants", result.stdout)
        self.assertIn("Cancelled after dry run", result.stdout)
        calls = self.calls.read_text().splitlines()
        self.assertEqual(len(calls), 1)
        self.assertIn("--dry-run", calls[0])

    def test_a_row_that_needs_a_review_stops_everything(self):
        self.write_summary(("one", "COMPLETE", "PASS"), ("two", "INCOMPLETE", "PENDING REVIEW"))
        result = self.run_script(str(self.summary), "Demo", "", "y", "n", "n")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("No badges were issued", result.stdout)
        self.assertFalse(self.calls.exists())


if __name__ == "__main__":
    unittest.main()
