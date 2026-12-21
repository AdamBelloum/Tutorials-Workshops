"""Offline tests for idempotent FL partition preparation (--reuse-existing)."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / (
    "scripts/workshops/federated-learning/prepare_fl_partitions.py"
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PartitionReuseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "data"
        self.partitions = self.root / "partitions"
        self.manifest = self.partitions / "partition-manifest.json"
        self.source = self.root / "source/train.csv"
        self.source.parent.mkdir(parents=True)
        with self.source.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(("image", "label"))
            for label in ("class_a", "class_b"):
                for index in range(12):
                    writer.writerow((f"{label}_{index}.png", label))
        self.original_source = self.source.read_bytes()

    def prepare(self, groups=2, *extra, expect_status=0):
        result = subprocess.run(
            [
                sys.executable, str(GENERATOR),
                "--groups", str(groups),
                "--data-root", str(self.root),
                "--reuse-existing", *extra,
            ],
            text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, expect_status, result.stderr)
        if expect_status:
            return result
        return json.loads(result.stdout)

    def snapshot(self):
        """Contents and modification times of every partition file."""
        return {
            str(path.relative_to(self.partitions)): (
                digest(path), path.stat().st_mtime_ns
            )
            for path in self.partitions.rglob("*") if path.is_file()
        }

    def contents(self):
        return {name: value[0] for name, value in self.snapshot().items()}

    def test_first_preparation_generates_a_split(self):
        summary = self.prepare()
        self.assertFalse(summary["reused"])
        self.assertEqual(set(summary["partition_rows"]), {"group_01", "group_02"})
        self.assertTrue(self.manifest.is_file())

    def test_preparing_twice_leaves_files_untouched(self):
        self.prepare()
        first = self.snapshot()
        summary = self.prepare()
        self.assertTrue(summary["reused"])
        self.assertEqual(self.snapshot(), first)
        self.assertEqual(self.source.read_bytes(), self.original_source)

    def test_regeneration_after_reset_gives_the_same_split(self):
        self.prepare()
        first = self.contents()
        shutil.rmtree(self.partitions)
        summary = self.prepare()
        self.assertFalse(summary["reused"])
        self.assertEqual(self.contents(), first)

    def test_different_worker_count_gives_a_new_split(self):
        self.prepare(groups=3)
        old_manifest = digest(self.manifest)
        summary = self.prepare(groups=2)
        self.assertFalse(summary["reused"])
        self.assertNotEqual(digest(self.manifest), old_manifest)
        self.assertEqual(json.loads(self.manifest.read_text())["groups"], 2)
        self.assertEqual(
            sorted(path.name for path in self.partitions.glob("group_*")),
            ["group_01", "group_02"],
        )

    def test_different_seed_gives_a_new_split(self):
        self.prepare()
        summary = self.prepare(2, "--seed", "7")
        self.assertFalse(summary["reused"])
        self.assertEqual(json.loads(self.manifest.read_text())["seed"], 7)

    def test_changed_source_gives_a_new_split(self):
        self.prepare()
        old_manifest = json.loads(self.manifest.read_text())
        with self.source.open("a", newline="") as handle:
            csv.writer(handle).writerow(("class_a_extra.png", "class_a"))
        summary = self.prepare()
        self.assertFalse(summary["reused"])
        new_manifest = json.loads(self.manifest.read_text())
        self.assertNotEqual(new_manifest["source_sha256"], old_manifest["source_sha256"])
        self.assertEqual(new_manifest["source_rows"], 25)

    def test_damaged_split_is_regenerated(self):
        damage = {
            "altered group file": lambda: (
                self.partitions / "group_01/train.csv"
            ).write_text("image,label\n"),
            "missing group file": lambda: (
                self.partitions / "group_02/train.csv"
            ).unlink(),
            "missing manifest": lambda: self.manifest.unlink(),
            "corrupt manifest": lambda: self.manifest.write_text("{not json"),
            "extra group directory": lambda: (
                self.partitions / "group_03"
            ).mkdir(),
            "old-style group directory": lambda: (
                self.partitions / "Group_01"
            ).mkdir(),
        }
        self.prepare()
        clean = self.contents()
        for name, apply in damage.items():
            with self.subTest(damage=name):
                apply()
                summary = self.prepare()
                self.assertFalse(summary["reused"])
                self.assertEqual(self.contents(), clean)

    def test_reuse_is_refused_with_an_explicit_output(self):
        result = self.prepare(
            2, "--partition-root", str(Path(self.temporary.name) / "other"),
            expect_status=1,
        )
        self.assertIn("--reuse-existing applies only", result.stderr)
        self.assertFalse(self.partitions.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
