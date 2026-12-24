"""The organiser chooses the time limit when creating or publishing an exam."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "scripts/workshops/assessment"
QUESTIONS = """assessment_title: "Demo"
mode: "%s"
%s
questions:
  - id: "qa1"
    type: "qa"
    content: "One?"
    options: ["A) yes", "B) no"]
    correct_answer: "A) yes"
"""


class ExamTimeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.exam = self.build()

    def build(self, mode="timed", duration="duration_minutes: 40"):
        source = self.folder / "demo.yaml"
        source.write_text(QUESTIONS % (mode, duration))
        exam = self.folder / "demo_exam.ipynb"
        subprocess.run([sys.executable, "-B", str(FOLDER / "build_exam.py"), str(source),
                        "--output", str(exam)], check=True, capture_output=True)
        return exam

    def tool(self, *arguments):
        return subprocess.run([sys.executable, "-B", str(FOLDER / "exam_time.py"),
                               str(self.exam), *arguments], capture_output=True, text=True)

    def ask(self, typed):
        return subprocess.run(["bash", str(FOLDER / "assessment-manager.sh"), "exam-time",
                               str(self.exam)], input=typed, capture_output=True, text=True,
                              env=dict(os.environ, PYTHON_BIN=sys.executable))

    def cells(self):
        return ["".join(c["source"]) for c in json.loads(self.exam.read_text())["cells"]]

    def test_the_time_changes_everywhere_and_nothing_else_does(self):
        before = self.cells()
        self.assertEqual(self.tool().stdout, "40\n")
        self.assertEqual(self.tool("--minutes", "55").returncode, 0)
        after = self.cells()
        self.assertEqual(self.tool().stdout, "55\n")
        self.assertIn("**Time limit:** 55 minutes", after[0])
        self.assertIn("duration_minutes=55,", after[1])
        self.assertEqual(before[2:], after[2:])
        details = json.loads(self.exam.read_text())["metadata"]["assessment"]
        self.assertEqual(details["duration_minutes"], 55)
        # Going back gives exactly the notebook that the builder wrote.
        self.tool("--minutes", "40")
        self.assertEqual(self.cells(), before)

    def test_an_exam_without_a_time_limit_can_get_one_and_lose_it(self):
        self.build("manual", "")
        self.assertEqual(self.tool().stdout, "0\n")
        self.tool("--minutes", "30")
        self.assertIn("mode='timed',", self.cells()[1])
        self.assertIn("Timed (auto-submit", self.cells()[0])
        self.tool("--minutes", "0")
        self.assertIn("duration_minutes=None,", self.cells()[1])
        self.assertIn("mode='manual',", self.cells()[1])
        self.assertIn("Unlimited", self.cells()[0])

    def test_the_personal_copy_of_a_participant_gets_the_chosen_time(self):
        self.tool("--minutes", "55")
        program = ("import assessment_tools as a; ns = {}; "
                   "import json; cells = json.load(open('demo_exam.ipynb'))['cells']; "
                   "exec(''.join(cells[1]['source']))")
        subprocess.run([sys.executable, "-B", "-c", program], input="Ann Example\n",
                       cwd=self.folder, check=True, capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(FOLDER), HOME=str(self.folder),
                                ASSESSMENT_SCRIPTS_DIR=str(FOLDER)))
        copy = json.loads((self.folder / "demo_exam_ann-example.ipynb").read_text())
        self.assertIn("duration_minutes=55,", "".join(copy["cells"][1]["source"]))

    def test_enter_keeps_the_time_and_a_number_changes_it(self):
        original = self.exam.read_bytes()
        self.assertIn("40 minutes", self.ask("\n").stdout)
        self.assertEqual(self.exam.read_bytes(), original)
        result = self.ask("abc\n601\n-5\n090\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.tool().stdout, "90\n")

    def test_no_answer_or_another_notebook_changes_nothing(self):
        original = self.exam.read_bytes()
        self.assertNotEqual(self.ask("").returncode, 0)
        self.assertEqual(self.exam.read_bytes(), original)
        self.exam.write_text('{"cells": []}')
        self.assertNotEqual(self.tool("--minutes", "20").returncode, 0)
        self.assertEqual(self.exam.read_text(), '{"cells": []}')

    def test_publish_asks_for_the_time_before_the_checksum(self):
        text = (ROOT / "scripts/workshops/controllers/assessment.sh").read_text()
        self.assertLess(text.index('exam-time "$exam_path"'), text.index('sha256sum -- "$exam_path"'))


if __name__ == "__main__":
    unittest.main()
