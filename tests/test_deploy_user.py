"""The Linux account of a deployment is a setting, not the name adam."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SERVICE = (
    "workshop_assets/federated-learning/runtime/server/fl-workshop-server.service.j2"
)
ROLES = (
    "fl_workshop_server_assets", "fl_workshop_server_runtime",
    "jupyterhub_deployment",
)


class DeployUserTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.environment = {
            key: value for key, value in os.environ.items()
            if key != "ANSIBLE_REMOTE_USER"
            and not key.startswith(("DIGITAFRICA_", "FLOWER_"))
        }
        self.environment["ANSIBLE_CONFIG"] = str(ROOT / "ansible.cfg")

    def inventory(self, settings):
        path = self.folder / "hosts.ini"
        path.write_text(
            "[tier2_server]\nserver ansible_connection=local "
            f"ansible_python_interpreter=/usr/bin/python3 {settings}\n"
        )
        return path

    def run_ok(self, *command, **options):
        result = subprocess.run(
            command, cwd=ROOT, env={**self.environment, **options},
            text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def rendered(self, settings):
        """Values each role would use, and the installed service file.

        The roles are copies with the real defaults and one harmless task, so
        inventory settings override the defaults exactly as in a deployment.
        """
        for role in ROLES:
            defaults = self.folder / "roles" / role / "defaults/main.yml"
            defaults.parent.mkdir(parents=True)
            shutil.copy(ROOT / "roles" / role / "defaults/main.yml", defaults)
            tasks = self.folder / "roles" / role / "tasks/main.yml"
            tasks.parent.mkdir()
            tasks.write_text(
                "- ansible.builtin.copy:\n"
                f"    dest: {self.folder}/{role}.txt\n"
                "    content: \"{{ deploy_user }} {{ fl_runtime_root | default('-') }}"
                " {{ fl_venv | default('-') }}\"\n"
            )
        with (self.folder / "roles/fl_workshop_server_runtime/tasks/main.yml").open("a") as tasks:
            tasks.write(
                "- ansible.builtin.template:\n"
                f"    src: {ROOT / SERVICE}\n    dest: {self.folder}/service\n"
            )
        playbook = self.folder / "play.yml"
        # One play per role, as in the real playbooks.
        playbook.write_text("".join(
            "- hosts: tier2_server\n  gather_facts: false\n  become: false\n"
            f"  vars: {{fl_workshop_client_hosts: [one, two]}}\n  roles: [{role}]\n"
            for role in ROLES
        ))
        self.run_ok("ansible-playbook", "-i", str(self.inventory(settings)), str(playbook))
        return [(self.folder / f"{role}.txt").read_text() for role in ROLES], (
            self.folder / "service"
        ).read_text()

    def check(self, settings, user):
        values, service = self.rendered(settings)
        root, venv = f"/home/{user}/fl-workshop", f"/home/{user}/.venvs/fl-workshop"
        self.assertEqual(
            values, [f"{user} {root} -", f"{user} {root} {venv}", f"{user} - -"]
        )
        for line in (
            f"User={user}", f"Group={user}",
            f"WorkingDirectory={root}/app/server",
            f"ExecStart={venv}/bin/python {root}/app/server/server.py",
        ):
            self.assertIn(line, service.splitlines())
        output = self.run_ok(
            "bash", "-c", "source scripts/lib/common.sh; deployment_user",
            DIGITAFRICA_INVENTORY=str(self.folder / "hosts.ini"),
            DIGITAFRICA_DEPLOYMENT_GROUP="tier2_server",
        )
        self.assertEqual(output, f"{user}\n")

    def test_without_a_setting_ansible_cfg_decides(self):
        self.check("", "adam")

    def test_inventory_user_is_used_everywhere(self):
        self.check("ansible_user=ubuntu", "ubuntu")

    def test_deploy_user_can_be_set_separately(self):
        self.check("ansible_user=ubuntu deploy_user=workshop", "workshop")

    def test_no_file_that_runs_names_the_account(self):
        # The wizard's suggestion, ansible.cfg and the inventory may name it.
        listed = self.run_ok(
            "git", "ls-files", "roles", "playbooks", "scripts", SERVICE
        ).splitlines()
        found = [
            name for name in listed
            if name != "scripts/admin/setup-wizard.sh" and re.search(
                r"\badam\b", (ROOT / name).read_text(errors="ignore")
            )
        ]
        self.assertEqual(found, [])

    def test_wizard_accepts_other_accounts_but_not_root(self):
        text = (ROOT / "scripts/admin/setup-wizard.sh").read_text()
        functions = "\n".join(
            re.search(rf"^{name}\(\) \{{.*?^\}}$", text, re.M | re.S).group(0)
            for name in ("validate_identifier", "collect_topology")
        )
        script = f"""
die() {{ echo "$*" >&2; exit 1; }}
DEPLOYMENT_TIER=tier2
validate_host() {{ :; }}
prompt_required() {{
  [[ $1 != ADMIN_USER ]] || {{ echo "accepted $SSH_USER"; exit 0; }}
  printf -v "$1" %s "$ANSWER"
}}
{functions}
collect_topology
"""
        for user, accepted in (("adam", True), ("ubuntu", True), ("root", False)):
            with self.subTest(user=user):
                result = subprocess.run(
                    ["bash", "-c", script], text=True, capture_output=True,
                    env={**self.environment, "ANSWER": user}, timeout=20,
                )
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                self.assertEqual(f"accepted {user}\n" == result.stdout, accepted)


if __name__ == "__main__":
    unittest.main()
