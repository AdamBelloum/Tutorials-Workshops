"""Offline checks for Introduction to AI file delivery."""

from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "roles/k8s_apps/templates/jhub-values.yaml.j2"


class Module2DeliveryTests(unittest.TestCase):
    def deliver(self, mode, released="false"):
        """Run the Module 2 part of the seed hook; return the copied files."""
        text = TEMPLATE.read_text()
        start = text.index("          # Module 2 provides only the teaching track")
        end = text.index("          # Module 3 follows the same protected", start)
        variables = "\n".join(
            line.strip() for line in text.splitlines()
            if line.strip().startswith("module2_") and "=" in line
        )
        with tempfile.TemporaryDirectory() as home:
            variables = variables.replace("/home/jovyan", home)
            script = f"""
set -eu
{variables}
workshop_type=introduction-to-ai
workshop_module=module2
mode={mode}
solutions_released={released}
chown() {{ :; }}
write_receipt_if_absent() {{ :; }}
copy_seed_file() {{ echo "$1 ${{2#{home}/}} $3"; }}
{text[start:end]}
"""
            result = subprocess.run(
                ["bash", "-c", script], text=True, capture_output=True,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.splitlines()

    @staticmethod
    def expected(track):
        return [
            f"/seed/introduction-to-ai/module2/{track}/{name} "
            f"Introduction-to-AI/Module-2/{track}/{name} false"
            for name in (
                "00_START_HERE.md", f"02_foundations_of_ml_{track}.ipynb",
            )
        ]

    def test_each_track_receives_start_page_and_notebook(self):
        for mode in ("beginner", "advanced"):
            with self.subTest(mode=mode):
                self.assertEqual(self.deliver(mode), self.expected(mode))

    def test_released_solutions_include_start_page(self):
        self.assertEqual(
            self.deliver("advanced", "true"),
            self.expected("advanced") + self.expected("solutions"),
        )


if __name__ == "__main__":
    unittest.main()
