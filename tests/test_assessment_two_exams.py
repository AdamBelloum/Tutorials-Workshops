"""One participant can take two exams of the same module, and both are graded."""
import hashlib
import json
import os
from pathlib import Path
import pty
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "scripts/workshops/assessment"
QUESTIONS = """assessment_title: "%s"
mode: "timed"
duration_minutes: 40
questions:
  - id: "qa1"
    type: "qa"
    content: "One?"
    options: ["A) yes", "B) no"]
    correct_answer: "A) yes"
"""
MODEL = """### `qa1`
- **type:** `qa`
- **graded:** `true`
- **points:** `1`

#### `answer_key`
```yaml
correct_letter: A
```
"""
CONTEXT = 'load_workshop_context() { WORKSHOP_CONTEXT_REPOSITORY_ROOT="%s"; }\n'
PERSON = "ann-example"


def build(folder, name):
    source = folder / (name + ".yaml")
    source.write_text(QUESTIONS % name)
    exam = folder / (name + "_exam.ipynb")
    subprocess.run([sys.executable, "-B", str(TOOLS / "build_exam.py"), str(source),
                    "--output", str(exam)], check=True, capture_output=True)
    return exam


class TwoExamsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / "repository"
        self.folder = self.root / "workshop_assets" / "cloud/module3-x/assessment"
        self.folder.mkdir(parents=True)
        tools = self.root / "scripts/workshops/assessment"
        shutil.copytree(TOOLS, tools, ignore=shutil.ignore_patterns("__pycache__"))
        (tools.parent / "lib").mkdir()
        (tools.parent / "lib/workshop-context.sh").write_text(CONTEXT % self.root)
        self.grade_script = tools / "grade-exam.sh"
        for name in ("quiz_a", "quiz_b"):
            build(self.folder, name)
            (self.folder / (name + "_answer_model")).write_text(MODEL)

    def collect(self, name, answer):
        """Place one submission with the real finalizer; same person, same second."""
        stage = self.base / ("stage_" + name)
        (stage / "worker").mkdir(parents=True)
        stamp = "20261224T140500"
        file_name = "group_01_p%s_%s.ipynb" % (
            hashlib.sha256(PERSON.encode()).hexdigest()[:16], stamp)
        notebook = (self.folder / (name + "_exam.ipynb")).read_bytes()
        state = json.dumps({"participant": "Ann Example", "username": "group_01",
                            "email": "ann@example.org", "submitted": True,
                            "cell_answers": {"qa1": answer}}).encode()
        item = {"group": "group_01", "person": PERSON, "timestamp": stamp, "name": file_name}
        for data, suffix, target in ((notebook, "", item),
                                     (state, ".state.json", item.setdefault("state", {}))):
            (stage / "worker" / (file_name + suffix)).write_bytes(data)
            target.update(name=file_name + suffix, size=len(data),
                          sha256=hashlib.sha256(data).hexdigest())
        (stage / "worker/manifest.json").write_text(json.dumps({"items": [item], "problems": []}))
        return subprocess.run(
            [sys.executable, "-B", str(TOOLS / "finalize_collected.py"), "--staging", str(stage),
             "--dest", str(self.folder / "submissions" / name),
             "--workshop", "cloud", "--module-dir", "module3-x"], capture_output=True, text=True)

    def grade(self, typed):
        reports = self.base / "reports"
        controller, terminal = pty.openpty()
        environment = dict(os.environ, DIGITAFRICA_ASSESSMENT_REPORTS_DIR=str(reports),
                           PATH=str(Path(sys.executable).parent) + ":" + os.environ["PATH"])
        try:
            os.write(controller, typed.encode())
            result = subprocess.run(["bash", str(self.grade_script)], stdin=terminal,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, env=environment, timeout=30)
        finally:
            os.close(controller)
            os.close(terminal)
        return result, sorted(reports.glob("*/summary.csv"))

    def test_both_exams_of_one_person_are_graded_separately(self):
        for name, answer in (("quiz_a", "A"), ("quiz_b", "B")):
            result = self.collect(name, answer)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(list((self.folder / "submissions" / name).glob("*.ipynb"))), 1)
        first, _ = self.grade("1\n1\n")
        self.assertEqual(first.returncode, 0, first.stdout)
        self.assertIn("quiz_a_answer_model", first.stdout)
        second, summaries = self.grade("1\n2\n")
        self.assertEqual(second.returncode, 0, second.stdout)
        self.assertIn("quiz_b_answer_model", second.stdout)
        self.assertEqual(len(summaries), 2)
        self.assertIn("quiz_a", summaries[0].parent.name)
        self.assertRegex(summaries[0].read_text(), r"\bPASS\b")
        self.assertIn("NO PASS", summaries[1].read_text())
        self.assertNotIn("NO PASS", summaries[0].read_text())

    def test_a_missing_answer_model_is_never_replaced_by_the_other_one(self):
        (self.folder / "quiz_b_answer_model").unlink()
        self.collect("quiz_b", "A")
        result, summaries = self.grade("1\n2\n")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("No answer model for this exam", result.stdout)
        self.assertEqual(summaries, [])

    def test_one_exam_with_another_model_name_still_works(self):
        for path in self.folder.glob("quiz_b*"):
            path.unlink()
        (self.folder / "quiz_a_answer_model").rename(self.folder / "other_answer_model")
        self.collect("quiz_a", "A")
        result, summaries = self.grade("1\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(len(summaries), 1)

    def test_the_shared_submissions_folder_is_refused(self):
        stage = self.base / "empty"
        stage.mkdir()
        for destination in ("submissions", "submissions/a/b", "other/quiz_a"):
            with self.subTest(destination=destination):
                result = subprocess.run(
                    [sys.executable, "-B", str(TOOLS / "finalize_collected.py"), "--staging",
                     str(stage), "--dest", str(self.folder / destination),
                     "--workshop", "cloud", "--module-dir", "module3-x"],
                    capture_output=True, text=True)
                self.assertIn("--dest must be", result.stderr)

    def test_each_exam_starts_when_the_folder_holds_two(self):
        home = self.base / "home"
        home.mkdir()
        for name in ("quiz_a", "quiz_b"):
            shutil.copy(self.folder / (name + "_exam.ipynb"), home)
        for name in ("quiz_a", "quiz_b"):
            program = ("import json; cells = json.load(open('%s_exam.ipynb'))['cells']; "
                       "exec(''.join(cells[1]['source']))" % name)
            subprocess.run([sys.executable, "-B", "-c", program], input="Ann Example\n",
                           cwd=home, check=True, capture_output=True, text=True,
                           env=dict(os.environ, HOME=str(home), ASSESSMENT_SCRIPTS_DIR=str(TOOLS)))
            self.assertTrue((home / ("%s_exam_%s.ipynb" % (name, PERSON))).is_file())


if __name__ == "__main__":
    unittest.main()
