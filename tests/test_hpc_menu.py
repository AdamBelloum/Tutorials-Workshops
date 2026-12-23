"""HPC is one workshop in the organiser menu: OpenMP and MPI together."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTROLLER = ROOT / "scripts/workshops/controllers/hpc.sh"
STUBS = '''
set -euo pipefail
workshop_ui_heading() { echo "heading $*"; }
workshop_ui_section() { :; }
workshop_ui_option() { echo "option $*"; }
workshop_ui_prompt() { :; }
source "$1"
'''


def bash(script, answers=""):
    return subprocess.run(
        ["bash", "-c", STUBS + script, "test", str(CONTROLLER)],
        input=answers, capture_output=True, text=True, timeout=30)


class HpcMenuTests(unittest.TestCase):
    def test_one_menu_with_one_beginner_publication(self):
        result = bash("run_hpc_menu", "0\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("heading"), 1)
        self.assertEqual(result.stdout.count("Publish Beginner"), 1)
        self.assertIn("option 3 Publish Beginner workshop: OpenMP and MPI",
                      result.stdout)

    def test_each_item_runs_its_action(self):
        result = bash('''
hpc_prepare_workspace() { echo "ran prepare"; }
hpc_show_status() { echo "ran status"; }
hpc_publish() { echo "ran publish"; }
run_hpc_menu
''', "1\n2\n3\n4\n5\n0\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [line for line in result.stdout.splitlines() if line.startswith("ran")],
            ["ran prepare", "ran status", "ran publish"])
        self.assertEqual(result.stdout.count("No changes made."), 2)

    def publish(self, answer):
        return bash(f'''
DIGITAFRICA_NAMESPACE=digitafrica
ACCOUNT_ARGS=()
HPC_COHORT_WORKFLOW=/bin/true
build_account_args() {{ :; }}
ensure_workshop_activation_allowed() {{ echo "guard $*"; }}
confirm() {{ return {answer}; }}
log() {{ echo "$*"; }}
hpc_prepare_workspace() {{ echo "prepare"; }}
run_deployment_remote() {{ echo "remote $*"; }}
run_application_reconciliation() {{ echo "reconcile $*"; }}
hpc_publish
''')

    def test_publication_prepares_the_files_before_selecting_the_workshop(self):
        result = self.publish(0)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        steps = [out.index(text) for text in (
            "guard hpc", "\nprepare\n", '"workshop_type":"hpc"',
            "reconcile --enable-hpc-runtime",
            "HPC publication (OpenMP and MPI) completed")]
        self.assertEqual(steps, sorted(steps))

    def test_declined_publication_changes_nothing(self):
        result = self.publish(1)
        self.assertEqual(result.returncode, 0, result.stderr)
        for text in ("\nprepare\n", "remote", "reconcile "):
            self.assertNotIn(text, result.stdout)

    def test_helper_paths_exist(self):
        result = bash('printf "%s\\n" "$HPC_WORKSPACE_HELPER" "$HPC_COHORT_WORKFLOW"')
        paths = result.stdout.split()
        self.assertEqual(len(paths), 2)
        for path in paths:
            self.assertTrue(Path(path).is_file(), path)


if __name__ == "__main__":
    unittest.main()
