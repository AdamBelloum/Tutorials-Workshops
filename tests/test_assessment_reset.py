"""The assessment reset finds submissions and their recorded answers."""
import os
from pathlib import Path
import pty
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/workshops/assessment/reset-assessment-artifacts.sh"


class AssessmentResetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.assets = Path(temporary.name)
        assessment = self.assets / "cloud/module1/assessment"
        self.remove = [assessment / "submissions/a.ipynb",
                       assessment / "submissions/a.ipynb.state.json",
                       assessment / "submissions/left-behind.ipynb.state.json",
                       assessment / "submissions/quiz_a/a.ipynb",
                       assessment / "submissions/quiz_a/a.ipynb.state.json"]
        without_module = self.assets / "federated/assessment"
        self.remove += [without_module / "submissions/fl/a.ipynb",
                        without_module / "submissions/fl/a.ipynb.state.json"]
        self.empty = [assessment / "submissions/quiz_a", without_module / "submissions/fl"]
        self.keep = [assessment / "submissions/other.state.json",
                     assessment / "submissions/notes.txt",
                     assessment / "submissions/quiz_b/notes.txt",
                     assessment / "submissions/quiz_b/reports/20261225T100000Z/summary.csv",
                     without_module / "submissions/lab/reports/20261225T100000Z/report-1.md",
                     without_module / "fl_exam.ipynb",
                     assessment / "exam.ipynb", assessment / "exam.ipynb.state.json",
                     assessment / "tmp/old.ipynb.state.json"]
        for path in self.remove + self.keep:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")

    def run_script(self, answer=None):
        environment = dict(os.environ, ASSESSMENT_ASSETS_DIR=str(self.assets))
        options = dict(env=environment, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, timeout=10)
        if answer is None:
            return subprocess.run([str(SCRIPT)], stdin=subprocess.DEVNULL, **options)
        controller, terminal = pty.openpty()
        try:
            os.write(controller, answer.encode() + b"\n")
            return subprocess.run([str(SCRIPT)], stdin=terminal, **options)
        finally:
            os.close(controller)
            os.close(terminal)

    def existing(self, paths):
        return [path for path in paths if path.exists()]

    def test_confirmed_removal(self):
        result = self.run_script("y")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.existing(self.remove), [])
        self.assertEqual(self.existing(self.empty), [])
        self.assertEqual(self.existing(self.keep), self.keep)

    def test_nothing_is_removed_without_confirmation(self):
        for answer in ("n", None):
            with self.subTest(answer=answer):
                result = self.run_script(answer)
                self.assertEqual(result.returncode, 2, result.stdout)
                self.assertIn("left-behind.ipynb.state.json", result.stdout)
                self.assertEqual(self.existing(self.remove), self.remove)

    def test_only_a_left_behind_answer_file_is_still_reported(self):
        for path in self.remove[:2] + self.remove[3:]:
            path.unlink()
        result = self.run_script()
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("left-behind.ipynb.state.json", result.stdout)


if __name__ == "__main__":
    unittest.main()
