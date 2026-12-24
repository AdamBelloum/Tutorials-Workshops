"""Small protections that need no extra deployment step (L3, M6, M7)."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = ROOT / "scripts/admin/keycloak-bootstrap.sh"


class ProportionateSecurityTest(unittest.TestCase):
    def test_notebooks_do_not_point_to_an_external_mlflow_server(self):
        for name in ("templates/jhub-values.yaml.j2", "files/20-jupyterhub.yaml.example"):
            self.assertNotIn("MLFLOW", (ROOT / "roles/k8s_apps" / name).read_text())

    def test_join_token_is_kept_out_of_the_ansible_output(self):
        tasks = yaml.safe_load((ROOT / "roles/k3s_agent/tasks/install.yml").read_text())
        for name in ("Read k3s node token from server", "Set join token"):
            task = next(t for t in tasks if t["name"] == name)
            self.assertIs(task["no_log"], True)
        install = next(t for t in tasks if t["name"].startswith("Install k3s agent"))
        self.assertNotIn("k3s_join_token", install["ansible.builtin.shell"])
        self.assertEqual(install["environment"], {"K3S_TOKEN": "{{ k3s_join_token }}"})
        server = (ROOT / "roles/k3s_server/tasks/install.yml").read_text()
        self.assertNotIn("node-token", server)

    def test_both_realms_limit_wrong_passwords_and_keep_other_settings(self):
        text = BOOTSTRAP.read_text()
        function = "limit_wrong_passwords() {" + text.split(
            "limit_wrong_passwords() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        main = text.split("\nmain() {", 1)[1]
        for realm in ('"$REALM"', '"$ADMIN_REALM"'):
            self.assertIn(f"limit_wrong_passwords {realm}\n", main)
        with tempfile.TemporaryDirectory() as folder:
            sent = Path(folder, "sent.json")
            script = function + """
set -euo pipefail
info() { :; }
urlencode() { printf '%s' "$1"; }
api() {
  [[ "$1" == token && "$3" == admin/realms/demo ]] || exit 9
  case "$2" in
    GET) printf '%s' '{"realm":"demo","enabled":true,"sslRequired":"external"}' ;;
    PUT) printf '%s' "$4" >"$SENT" ;;
  esac
}
MASTER_TOKEN=token
limit_wrong_passwords demo
"""
            subprocess.run(["bash", "-c", script], check=True,
                           env={**os.environ, "SENT": str(sent)})
            self.assertEqual(json.loads(sent.read_text()), {
                "realm": "demo", "enabled": True, "sslRequired": "external",
                "bruteForceProtected": True, "permanentLockout": False,
                "failureFactor": 10, "waitIncrementSeconds": 60,
                "maxFailureWaitSeconds": 900,
            })


if __name__ == "__main__":
    unittest.main()
