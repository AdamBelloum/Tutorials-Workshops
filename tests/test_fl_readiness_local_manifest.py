"""The FL readiness check compares workers with the local partition manifest."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

READINESS = Path(__file__).resolve().parents[1] / (
    "scripts/workshops/federated-learning/check-workshop-readiness.sh"
)


def local_manifest_block():
    """The readiness lines that derive the expected manifest checksum."""
    text = READINESS.read_text()
    match = re.search(
        r'^LOCAL_PARTITION_MANIFEST=.*?^fi$', text, flags=re.MULTILINE | re.DOTALL
    )
    if match is None:
        raise AssertionError("local partition manifest block not found")
    return match.group(0)


class ReadinessLocalManifestTests(unittest.TestCase):
    def expected_checksum(self, repository_root):
        script = (
            'REPOSITORY_ROOT="$1"\n'
            + local_manifest_block()
            + '\nprintf "%s" "$LOCAL_PARTITION_MANIFEST_SHA256"\n'
        )
        result = subprocess.run(
            ["bash", "-c", script, "readiness-block", str(repository_root)],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_checksum_comes_from_local_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = root / "data/partitions/partition-manifest.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text('{"groups": 2}\n')
            self.assertEqual(
                self.expected_checksum(root),
                hashlib.sha256(manifest.read_bytes()).hexdigest(),
            )

    def test_missing_local_manifest_gives_no_checksum(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(self.expected_checksum(Path(temporary)), "")

    def test_missing_local_manifest_fails_with_guidance(self):
        text = READINESS.read_text()
        self.assertIn(
            'is_sha256 "$LOCAL_PARTITION_MANIFEST_SHA256" || fail '
            '"Local partition manifest is missing',
            text,
        )
        self.assertIn("Run FL preparation first.", text)

    def test_workers_are_compared_with_the_local_checksum(self):
        text = READINESS.read_text()
        self.assertIn(
            'export EXPECTED_MANIFEST_SHA256="$LOCAL_PARTITION_MANIFEST_SHA256"',
            text,
        )
        self.assertNotIn("PARTITION_MANIFEST_SHA256=", text.replace(
            "LOCAL_PARTITION_MANIFEST_SHA256=", ""
        ))
        self.assertNotIn('"$PARTITION_MANIFEST_SHA256"', text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
