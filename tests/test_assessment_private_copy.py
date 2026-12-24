"""Create exam offers to copy the exam files to the private repository."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/workshops/assessment/assessment-manager.sh"
FOLDER = Path("workshop_assets") / "cloud/module1-x/assessment"
QUESTION = "Copy these files to the private repository?"
# Stands in for build_exam.py: writes the file named after --output.
BUILDER = """import sys
if "--output" in sys.argv:
    open(sys.argv[sys.argv.index("--output") + 1], "w").write("exam")
"""
# Stands in for exam_time.py: the exam has a limit of 30 minutes.
EXAM_TIME = "print(30)"


class PrivateCopyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.public = base / "public"
        self.private = base / "Tutorials-Workshops-assessments"
        self.source = self.public / FOLDER
        self.stored = self.private / FOLDER
        self.source.mkdir(parents=True)
        script = self.public / SCRIPT
        script.parent.mkdir(parents=True)
        shutil.copy(ROOT / SCRIPT, script)
        (script.parent / "build_exam.py").write_text(BUILDER)
        (script.parent / "exam_time.py").write_text(EXAM_TIME)
        (self.private / ".git").mkdir(parents=True)
        (self.private / "workshop_assets").mkdir()
        (self.source / "quiz.yaml").write_text("questions")
        (self.source / "quiz_answer_model").write_text("answers")

    def create_exam(self, answer, **extra):
        environment = {k: v for k, v in os.environ.items()
                       if k != "DIGITAFRICA_ASSESSMENTS_REPO"}
        environment.update(extra)
        # question list 1, all questions, keep the time, then the answer about the copy
        return subprocess.run(
            ["bash", str(self.public / SCRIPT), "generate", "cloud", "module1"],
            input="1\n\n\n" + answer, env=environment, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, timeout=20)

    def names(self):
        return sorted(p.name for p in self.stored.glob("*"))

    def assert_exam_created(self, result):
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertTrue((self.source / "quiz_exam.ipynb").is_file())

    def test_yes_copies_the_three_files(self):
        result = self.create_exam("y\n")
        self.assert_exam_created(result)
        self.assertEqual(self.names(), ["quiz.yaml", "quiz_answer_model", "quiz_exam.ipynb"])
        self.assertIn("Not committed yet", result.stdout)

    def test_no_empty_answer_or_end_of_input_copies_nothing(self):
        for answer in ("n\n", "\n", ""):
            with self.subTest(answer=answer):
                (self.source / "quiz_exam.ipynb").unlink(missing_ok=True)
                result = self.create_exam(answer)
                self.assert_exam_created(result)
                self.assertFalse(self.stored.exists())

    def test_no_question_without_a_private_repository(self):
        shutil.rmtree(self.private)
        result = self.create_exam("y\n")
        self.assert_exam_created(result)
        self.assertNotIn("Copy to the private repository:", result.stdout)
        self.assertFalse(self.private.exists())

    def test_a_folder_inside_the_public_repository_is_refused(self):
        inside = self.public / "inside"
        (inside / ".git").mkdir(parents=True)
        (inside / "workshop_assets").mkdir()
        result = self.create_exam("y\n", DIGITAFRICA_ASSESSMENTS_REPO=str(inside))
        self.assert_exam_created(result)
        self.assertIn("must be outside", result.stdout)
        self.assertFalse((inside / FOLDER).exists())

    def test_with_two_exams_only_the_matching_answer_model_is_copied(self):
        (self.source / "test_answer_model").write_text("other")
        self.assert_exam_created(self.create_exam("y\n"))
        self.assertNotIn("test_answer_model", self.names())
        self.assertIn("quiz_answer_model", self.names())

    def test_an_unclear_answer_model_is_reported_and_not_copied(self):
        (self.source / "quiz_answer_model").rename(self.source / "a_answer_model")
        (self.source / "b_answer_model").write_text("other")
        result = self.create_exam("y\n")
        self.assert_exam_created(result)
        self.assertIn("will NOT be copied", result.stdout)
        self.assertEqual(self.names(), ["quiz.yaml", "quiz_exam.ipynb"])

    def test_a_changed_file_is_updated(self):
        self.stored.mkdir(parents=True)
        (self.stored / "quiz.yaml").write_text("old")
        self.create_exam("y\n")
        self.assertEqual((self.stored / "quiz.yaml").read_text(), "questions")


if __name__ == "__main__":
    unittest.main()
