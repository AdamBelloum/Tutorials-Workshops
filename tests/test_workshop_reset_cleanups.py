"""The main reset runs the cleanup of every workshop (fake reset scripts)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "scripts/workshops/reset-workshops.sh").read_text()
START = "# BEGIN WORKSHOP CLEANUPS"
END = "# END WORKSHOP CLEANUPS"
if SOURCE.count(START) != 1 or SOURCE.count(END) != 1:
    raise RuntimeError("Expected unique workshop cleanup boundaries")
BLOCK = SOURCE.split(START, 1)[1].split(END, 1)[0]

SCRIPTS = {
    "fl": "federated-learning/reset-federated-learning-workshop.sh",
    "spark": "big-data/reset-workshop.sh",
    "hpc": "hpc/reset-workshop.sh",
    "module3": "cloud-computing-soa/reset-workshop.sh",
}
ALL_CALLS = [
    "fl --data-only",
    "spark --runtime-only --module spark",
    "hpc --runtime-only --module openmp-01-basics",
    "module3 --runtime-only --module module3",
]


def run_cleanups(failing=()):
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary)
        log = base / "calls.log"
        for name, relative in SCRIPTS.items():
            script = base / relative
            script.parent.mkdir()
            # Reading input proves that a cleanup cannot consume the organiser's answers.
            script.write_text(
                f'#!/bin/sh\nread -r answer && echo "{name} READ INPUT" >> "{log}"\n'
                f'echo "{name} $*" >> "{log}"\nexit {7 if name in failing else 0}\n')
            script.chmod(0o700)
        setup = (
            "set -euo pipefail\n"
            f"SCRIPT_DIR='{base}'\nFL_RESET_HELPER='{base / SCRIPTS['fl']}'\n"
            "fail() { printf 'ERROR: %s\\n' \"$*\" >&2; exit 1; }\n")
        environment = {k: v for k, v in os.environ.items() if k not in ("BASH_ENV", "ENV")}
        result = subprocess.run(
            ["bash", "-c", setup + BLOCK + "\necho WORKSPACES\n"],
            input="y\ny\ny\ny\n", env=environment,
            capture_output=True, text=True, timeout=10)
        return result, log.read_text().splitlines()


class WorkshopCleanupTests(unittest.TestCase):
    def test_every_workshop_is_cleaned(self):
        result, calls = run_cleanups()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, ALL_CALLS)
        self.assertIn("WORKSPACES", result.stdout)

    def test_a_failure_does_not_stop_the_others_but_blocks_workspaces(self):
        for name in SCRIPTS:
            with self.subTest(failing=name):
                result, calls = run_cleanups([name])
                self.assertEqual(result.returncode, 1)
                self.assertEqual(calls, ALL_CALLS)
                self.assertNotIn("WORKSPACES", result.stdout)
                self.assertIn("cleanup remains in_progress", result.stderr)

    def test_all_failures_and_only_failures_are_listed(self):
        result, _ = run_cleanups(["spark", "module3"])
        listed = [line for line in result.stderr.splitlines() if line.startswith("  - ")]
        self.assertEqual(
            listed, ["  - Big Data (Spark)", "  - Cloud Computing SOA Module 3"])

    def test_real_scripts_exist_and_are_executable(self):
        for relative in SCRIPTS.values():
            self.assertTrue(os.access(ROOT / "scripts/workshops" / relative, os.X_OK), relative)

    def test_order_in_the_reset(self):
        positions = [SOURCE.index(text) for text in (
            '"cleanup_status": "in_progress"',
            '"$FL_RESET_HELPER" --runtime-only',
            "\nstop_selected_participant_servers\n",
            START, END,
            '"$COHORT_HELPER" "${workspace_args[@]}"',
            '"$RECONCILIATION_HELPER" --neutral-for-reset',
            '{"op":"replace","path":"/data/cleanup_status","value":"complete"}',
        )]
        self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()
