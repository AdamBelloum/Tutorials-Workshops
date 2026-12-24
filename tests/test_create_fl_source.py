import contextlib
import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

SCRIPT = (Path(__file__).resolve().parents[1]
          / "scripts/workshops/federated-learning/create_fl_source.py")
spec = importlib.util.spec_from_file_location("create_fl_source", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def dataset_tail(change=0):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("cassavaleafdata/train/cbb/large.txt", b"x" * 500_000)
        archive.writestr("cassavaleafdata/test/0.jpg", b"")
        for disease, count in module.EXPECTED.items():
            for number in range(count - change):
                archive.writestr(
                    f"cassavaleafdata/train/{disease}/train-{disease}-{number}.jpg", b"")
    # Like the download: the start of the zip file is missing.
    return data.getvalue()[400_000:]


class CreateSourceTest(unittest.TestCase):
    def run_script(self, output, **download):
        text = io.StringIO()
        with mock.patch.object(module, "download_tail", **download) as called, \
                contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
            status = module.main(["--output", str(output)])
        return status, text.getvalue(), called

    def test_creates_one_line_per_training_photo(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder, "source/train.csv")
            status, _, _ = self.run_script(output, return_value=dataset_tail())
            lines = output.read_text().splitlines()
            self.assertEqual(status, 0)
            self.assertEqual(lines[0], "image,label")
            self.assertEqual(len(lines), 5657)
            self.assertIn("cassavaleafdata/train/cmd/train-cmd-438.jpg,3", lines)
            self.assertEqual([p.name for p in output.parent.iterdir()], ["train.csv"])

    def test_never_changes_an_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder, "train.csv")
            output.write_text("mine\n")
            status, text, called = self.run_script(output, return_value=b"")
            self.assertEqual((status, output.read_text()), (0, "mine\n"))
            self.assertIn("was not changed", text)
            called.assert_not_called()

    def test_leaves_nothing_behind_after_an_error(self):
        for download in ({"return_value": dataset_tail(change=1)},
                         {"return_value": b"no zip file"},
                         {"side_effect": OSError("offline")}):
            with self.subTest(download=str(download)[:40]), \
                    tempfile.TemporaryDirectory() as folder:
                status, text, _ = self.run_script(Path(folder, "train.csv"), **download)
                self.assertEqual((status, list(Path(folder).iterdir())), (1, []))
                self.assertIn("ERROR", text)


if __name__ == "__main__":
    unittest.main()
