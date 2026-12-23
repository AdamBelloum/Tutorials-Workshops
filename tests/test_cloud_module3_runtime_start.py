"""Starting the Module 3 runtime must not select the workshop."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTROLLER = ROOT / "scripts/workshops/cloud-computing-soa/module3-main.sh"


class Module3RuntimeStartTests(unittest.TestCase):
    def choose_start(self, guard_status, start_status=0):
        script = f'''
set -euo pipefail
source "{CONTROLLER}"
workshop_ui_heading() {{ :; }}
workshop_ui_section() {{ :; }}
workshop_ui_option() {{ :; }}
workshop_ui_prompt() {{ :; }}
ensure_workshop_activation_allowed() {{ echo "guard $*"; return {guard_status}; }}
cloud_module3_runtime_start() {{ echo "start"; return {start_status}; }}
run_deployment_remote() {{ echo "remote"; }}
cloud_module3_run_deployed() {{ echo "deployed $*"; }}
run_cloud_module3_menu
'''
        return subprocess.run(
            ["bash", "-c", script], input="5\n0\n",
            capture_output=True, text=True, timeout=30,
        )

    def test_start_checks_first_and_changes_no_workshop_state(self):
        result = self.choose_start(0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [line for line in result.stdout.splitlines() if line],
            ["guard cloud-computing-soa", "start"],
        )
        self.assertNotIn("did not complete", result.stderr)

    def test_refused_check_starts_nothing_and_returns_to_the_menu(self):
        result = self.choose_start(2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("start", result.stdout)
        self.assertIn("runtime start did not complete", result.stderr)

    def test_failed_start_is_reported(self):
        result = self.choose_start(0, start_status=1)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("runtime start did not complete", result.stderr)


if __name__ == "__main__":
    unittest.main()
