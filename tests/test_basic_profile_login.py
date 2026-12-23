"""The Basic profile needs real passwords: wizard, deployment and hub settings."""
import asyncio
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / "roles/k8s_apps"
PARTICIPANT = "participant-secret"
ADMIN = "administrator-secret-of-more-than-32"


class FakeSharedPassword:
    """Like JupyterHub 5.5.2: the name is compared as it was typed."""

    def normalize_username(self, username):
        return username.lower()

    async def authenticate(self, handler, data):
        return "administrator check" if data["username"] == "admin" else "participant check"


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.bin = self.folder / "bin"
        self.bin.mkdir()
        self.environment = {
            **os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}",
            "ANSIBLE_CONFIG": str(ROOT / "ansible.cfg"),
        }

    def program(self, name, text):
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + text)
        path.chmod(0o755)


class DeploymentTests(Folder):
    def deploy(self, participant=PARTICIPANT, admin=ADMIN, oidc=False):
        """Run the real tasks and render the real Helm values."""
        self.program("k3s", f'echo "$*" >>{self.folder}/calls\ncat >{self.folder}/secret.json\n'
                            "echo 'secret/jupyterhub-shared-password created'\n")
        files = {}
        for name, value in (("participant", participant), ("admin", admin)):
            if value is not None:
                path = self.folder / name
                path.write_text(value + "\n")
                files[f"jupyterhub_{name}_password_file"] = str(path)
        variables = {
            "digitafrica_deployment": {
                "digitafrica_namespace": "test", "expose_mode": "ingress",
                "tls_mode": "selfsigned",
                "jupyterhub": {
                    "jupyterhub_admin_users": ["admin"], "storage_class": "local-path",
                    "jupyterhub_public_url": "https://hub.example.org/jupyter", **files,
                },
            },
            "oidc": {
                "oidc_enabled": oidc, "oidc_client_id": "jupyterhub",
                "oidc_issuer_url": "https://hub.example.org/keycloak/realms/x",
                "oidc_scope": ["openid"], "oidc_username_claim": "preferred_username",
            },
            "fl_workshop_client_hosts": ["one", "two"],
            "fl_workshop_server_group": "server",
        }
        tasks = yaml.safe_load((ROLE / "tasks/install.yml").read_text())
        include = next(task for task in tasks
                       if task["name"] == "Prepare the JupyterHub passwords of the Basic profile")
        include["ansible.builtin.include_tasks"]["file"] = str(ROLE / "tasks/shared-password.yml")
        play = [{
            "hosts": "server", "gather_facts": False, "become": False,
            "vars_files": [str(ROLE / "defaults/main.yml")],
            "tasks": [include, {"ansible.builtin.template": {
                "src": str(ROLE / "templates/jhub-values.yaml.j2"),
                "dest": str(self.folder / "values.yaml"),
            }}],
        }]
        (self.folder / "play.yml").write_text(json.dumps(play))
        (self.folder / "variables.json").write_text(json.dumps(variables))
        (self.folder / "hosts.ini").write_text(
            "[all:vars]\nansible_connection=local\n"
            "ansible_python_interpreter=/usr/bin/python3\n"
            "[server]\nmain ansible_fqdn=main.example.org\n"
            "[workers]\none ansible_fqdn=one.example.org\ntwo ansible_fqdn=two.example.org\n"
        )
        result = subprocess.run(
            ["ansible-playbook", "-v", "-i", self.folder / "hosts.ini",
             "-e", f"@{self.folder}/variables.json", self.folder / "play.yml"],
            cwd=ROOT, env=self.environment, text=True, capture_output=True, timeout=90,
        )
        output = result.stdout + result.stderr
        for password in (participant, admin):
            if password:
                self.assertNotIn(password, output)
        return result.returncode, output

    def values(self):
        text = (self.folder / "values.yaml").read_text()
        self.assertNotIn(PARTICIPANT, text)
        self.assertNotIn(ADMIN, text)
        return yaml.safe_load(text)["hub"]

    def test_passwords_reach_the_hub_only_through_the_secret(self):
        code, output = self.deploy()
        self.assertEqual(code, 0, output)
        self.assertEqual((self.folder / "calls").read_text(), "kubectl apply -f -\n")
        secret = json.loads((self.folder / "secret.json").read_text())
        self.assertEqual(secret["metadata"],
                         {"name": "jupyterhub-shared-password", "namespace": "test"})
        self.assertEqual(
            {key: base64.b64decode(value).decode() for key, value in secret["data"].items()},
            {"participant-password": PARTICIPANT, "admin-password": ADMIN},
        )

        hub = self.values()
        self.assertEqual(hub["config"]["JupyterHub"]["authenticator_class"], "shared-password")
        self.assertEqual(hub["config"]["Authenticator"], {
            "allow_all": False, "allowed_users": ["group_01", "group_02", "admin"],
            "admin_users": ["admin"],
        })
        self.assertEqual(hub["extraVolumes"][0]["secret"]["secretName"],
                         secret["metadata"]["name"])
        self.assertEqual(hub["extraVolumeMounts"][0]["mountPath"],
                         "/etc/digitafrica/shared-password")
        self.assertEqual(hub["extraVolumes"][0]["name"], hub["extraVolumeMounts"][0]["name"])

        mounted = self.folder / "mounted"
        mounted.mkdir()
        code = hub["extraConfig"]["05-digitafrica-shared-password"].replace(
            "/etc/digitafrica/shared-password", str(mounted))
        settings = SimpleNamespace(
            SharedPasswordAuthenticator=SimpleNamespace(), JupyterHub=SimpleNamespace())
        module = ModuleType("jupyterhub.authenticators.shared")
        module.SharedPasswordAuthenticator = FakeSharedPassword
        modules = mock.patch.dict(sys.modules, {
            "jupyterhub": ModuleType("jupyterhub"),
            "jupyterhub.authenticators": ModuleType("jupyterhub.authenticators"),
            "jupyterhub.authenticators.shared": module,
        })
        modules.start()
        self.addCleanup(modules.stop)
        with self.assertRaisesRegex(RuntimeError, "password is missing"):
            exec(code, {"c": settings})
        for key, value in secret["data"].items():
            (mounted / key).write_bytes(base64.b64decode(value))
        exec(code, {"c": settings})
        self.assertEqual(vars(settings.SharedPasswordAuthenticator),
                         {"user_password": PARTICIPANT, "admin_password": ADMIN})
        login = settings.JupyterHub.authenticator_class()
        for name, check in {"admin": "administrator check", "Admin": "administrator check",
                            "Group_01": "participant check"}.items():
            self.assertEqual(asyncio.run(login.authenticate(None, {"username": name})), check)

    def test_deployment_stops_without_two_good_passwords(self):
        for name, passwords in {
            "no files": {"participant": None, "admin": None},
            "short participant": {"participant": "short-pass"},
            "short administrator": {"admin": "only-a-short-password"},
            "same password": {"participant": ADMIN},
        }.items():
            with self.subTest(name):
                code, output = self.deploy(**passwords)
                self.assertNotEqual(code, 0, output)
                self.assertIn("setup-wizard.sh", output)
                self.assertFalse((self.folder / "calls").exists())
                self.assertFalse((self.folder / "values.yaml").exists())
                for file in ("participant", "admin"):
                    (self.folder / file).unlink(missing_ok=True)

    def test_keycloak_login_is_not_affected(self):
        code, output = self.deploy(participant=None, admin=None, oidc=True)
        self.assertEqual(code, 0, output)
        self.assertFalse((self.folder / "calls").exists())
        hub = self.values()
        self.assertEqual(hub["config"]["JupyterHub"]["authenticator_class"], "generic-oauth")
        self.assertNotIn("shared-password", json.dumps(hub))

    def test_every_rendering_prepares_the_passwords_first(self):
        for name in ("install.yml", "cohort_mapping.yml"):
            tasks = yaml.safe_load((ROLE / "tasks" / name).read_text())
            position = next(index for index, task in enumerate(tasks) if task.get(
                "ansible.builtin.template", {}).get("src") == "jhub-values.yaml.j2")
            prepare, render = tasks[position - 1], tasks[position]
            options = prepare["ansible.builtin.include_tasks"]
            self.assertEqual(options["file"], "shared-password.yml")
            self.assertEqual(prepare.get("tags"), render.get("tags"))
            self.assertEqual(options.get("apply", {}).get("tags"), render.get("tags"))


class WizardTests(Folder):
    def setUp(self):
        super().setUp()
        self.program("ssh", "exit 0\n")
        self.repository = self.folder / "repository"
        for name in ("scripts/admin", "scripts/lib"):
            shutil.copytree(ROOT / name, self.repository / name)
        self.secrets = self.repository / "secrets/jupyterhub/192.0.2.1"

    def wizard(self, confirm="y"):
        # tier 2, Basic, server, account, administrator, workers, host, timezone
        answers = f"2\n1\n192.0.2.1\n\n\n192.0.2.2 192.0.2.3\n\n\n{confirm}\n"
        result = subprocess.run(
            [self.repository / "scripts/admin/setup-wizard.sh"], input=answers,
            env=self.environment, text=True, capture_output=True, timeout=60,
        )
        return result.returncode, result.stdout + result.stderr

    def test_passwords_are_created_once_and_never_shown(self):
        code, output = self.wizard()
        self.assertEqual(code, 0, output)
        files = [self.secrets / "participant.password", self.secrets / "admin.password"]
        passwords = [path.read_text().strip() for path in files]
        self.assertEqual([len(password) for password in passwords], [16, 40])
        settings = yaml.safe_load(
            (self.repository / "inventories/workshop/tier2/group_vars/all.yml").read_text())
        hub = settings["tier2"]["jupyterhub"]
        self.assertEqual(
            [hub["jupyterhub_participant_password_file"], hub["jupyterhub_admin_password_file"]],
            [str(path) for path in files],
        )
        for path, password in zip(files, passwords):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn(str(path), output)
            self.assertNotIn(password, output)
        self.assertEqual(self.secrets.stat().st_mode & 0o777, 0o700)

        code, output = self.wizard()
        self.assertEqual(code, 0, output)
        self.assertEqual([path.read_text().strip() for path in files], passwords)

        files[0].chmod(0o644)
        code, output = self.wizard()
        self.assertNotEqual(code, 0)
        self.assertIn("mode 0600", output)

    def test_nothing_is_created_without_confirmation(self):
        code, output = self.wizard(confirm="n")
        self.assertEqual(code, 0, output)
        self.assertFalse((self.repository / "secrets").exists())


if __name__ == "__main__":
    unittest.main()
