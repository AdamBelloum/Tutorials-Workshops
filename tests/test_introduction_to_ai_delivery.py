"""Offline checks for Introduction to AI file delivery and Module 1 publication."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "roles/k8s_apps/templates/jhub-values.yaml.j2"
MODULE1 = "scripts/workshops/introduction-to-ai/module1.sh"
NOTEBOOK = (
    "workshop_assets/introduction-to-ai/module1-symbolic-ai/"
    "01_symbolic_ai_tutorial.ipynb"
)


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


class Module1PublicationTests(unittest.TestCase):
    """Run the real module1.sh in a small copy with stub helpers."""

    def publish(self, answer):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stubs = {
                "scripts/workshops/lib/workshop-context.sh":
                    "load_workshop_context() { DIGITAFRICA_NAMESPACE=test;"
                    " DIGITAFRICA_INVENTORY=test; DIGITAFRICA_DEPLOYMENT_GROUP=test; }\n",
                "scripts/workshops/lib/organizer-runtime.sh":
                    "ensure_workshop_activation_allowed() { :; }\n",
                "scripts/workshops/identity/cohort-workshop.sh":
                    "#!/usr/bin/env bash\n",
                "scripts/lib/common.sh":
                    "log() { echo \"$*\"; }\n"
                    "die() { echo \"$*\" >&2; exit 1; }\n"
                    "print_heading() { :; }\n"
                    "require_command() { :; }\n"
                    "require_ansible_environment() { :; }\n"
                    "run_deployment_remote() { echo \"REMOTE:$1\"; }\n"
                    "confirm() { local r; read -r r; [[ $r == y ]]; }\n",
                "bin/ansible": "#!/usr/bin/env bash\necho \"ANSIBLE:$*\"\n",
            }
            for name, content in stubs.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
                path.chmod(0o755)
            for name in (MODULE1, NOTEBOOK):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name, root / name)

            environment = {
                key: value for key, value in os.environ.items()
                if not key.startswith("INTRODUCTION_TO_AI_")
            }
            environment["PATH"] = f"{root / 'bin'}:{environment['PATH']}"
            result = subprocess.run(
                ["bash", str(root / MODULE1), "publish-and-activate"],
                input=f"{answer}\n", text=True, capture_output=True,
                env=environment, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout, str(root / NOTEBOOK)

    def test_publishes_repository_notebook_without_release_settings(self):
        output, notebook = self.publish("y")
        self.assertIn(f"src='{notebook}'", output)
        self.assertIn("patch configmap digitafrica-workshop-state", output)
        self.assertIn("module1 (beginner) is now active", output)

    def test_declined_publication_changes_nothing(self):
        output, _ = self.publish("n")
        self.assertNotIn("ANSIBLE:", output)
        self.assertNotIn("REMOTE:", output)
        self.assertNotIn("is now active", output)
        self.assertIn("workshop state is unchanged", output)


if __name__ == "__main__":
    unittest.main()
