"""Installers are pinned and a failed download stops the task (audit M5).

`curl URL | sh` without pipefail runs an empty script when the download
fails, and the task still succeeds. get.k3s.io and Helm's `main` branch
serve whatever installer is newest. `creates: /usr/local/bin/k3s` skipped
an agent whose join had failed, so it was never retried.

Tier 0 roles are inherited from the template and not maintained here.
"""
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
TIER0_ONLY = {"docker", "k3s_tier0_single", "k8s_apps_tier0", "tier0_notebook_docker", "monitoring"}


def shell_tasks():
    """Yield (file, task name, script, task) for every shell task outside Tier 0 roles."""
    for path in sorted(ROOT.glob("roles/*/tasks/*.yml")) + sorted(ROOT.glob("playbooks/**/*.yml")):
        if path.parts[-3] in TIER0_ONLY:
            continue
        stack = [yaml.safe_load(path.read_text()) or []]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                for key in ("ansible.builtin.shell", "shell"):
                    script = node.get(key)
                    if isinstance(script, dict):
                        script = script.get("cmd")
                    if isinstance(script, str):
                        yield path.relative_to(ROOT), node.get("name", "?"), script, node
                for key in ("block", "rescue", "always", "tasks", "pre_tasks", "post_tasks"):
                    if key in node:
                        stack.append(node[key])


def task(path, name):
    tasks = yaml.safe_load((ROOT / path).read_text())
    return next(t for t in tasks if t.get("name") == name)


class InstallerDownloadTests(unittest.TestCase):
    def test_no_download_is_piped_into_a_shell_without_pipefail(self):
        # A download piped into sh/bash, possibly with env assignments in between.
        piped = re.compile(r"\b(curl|wget)\b[^\n|]*\|[^\n|]*(?<![\w-])(ba)?sh(\s|$)")
        for path, name, script, node in shell_tasks():
            if piped.search(script):
                with self.subTest(file=str(path), task=name):
                    self.assertIn("set -euo pipefail", script)
                    self.assertEqual(node.get("args", {}).get("executable"), "/bin/bash")

    def test_no_unpinned_installer_sources(self):
        for path, name, script, _ in shell_tasks():
            with self.subTest(file=str(path), task=name):
                self.assertNotIn("get.k3s.io", script)
                self.assertNotRegex(script, r"helm/helm/main/")

    def test_k3s_installs_are_pinned_and_retried_while_the_service_is_down(self):
        for role, service, name in (
            ("k3s_server", "k3s", "Install k3s server"),
            ("k3s_agent", "k3s-agent", "Install k3s agent (join configured k3s server)"),
        ):
            with self.subTest(role=role):
                path = f"roles/{role}/tasks/install.yml"
                install = task(path, name)
                script = install["ansible.builtin.shell"]
                self.assertIn("set -euo pipefail", script)
                self.assertIn("raw.githubusercontent.com/k3s-io/k3s/"
                              "{{ digitafrica_deployment.k3s_version | urlencode }}/install.sh", script)
                self.assertNotIn("creates", install.get("args", {}))
                check = yaml.safe_load((ROOT / path).read_text())
                check = next(t for t in check if "ansible.builtin.command" in t
                             and service in t["ansible.builtin.command"].split())
                self.assertFalse(check["changed_when"])
                self.assertFalse(check["failed_when"])
                self.assertEqual(install["when"], f"{check['register']}.rc != 0")

    def test_helm_installer_is_pinned(self):
        install = task("roles/k8s_apps/tasks/install.yml", "Install helm if missing")
        script = install["ansible.builtin.shell"]
        self.assertIn("set -euo pipefail", script)
        self.assertIn("helm/helm/{{ helm_version }}/scripts/get-helm-3", script)
        self.assertIn('DESIRED_VERSION="{{ helm_version }}"', script)
        defaults = yaml.safe_load((ROOT / "roles/k8s_apps/defaults/main.yml").read_text())
        self.assertRegex(defaults["helm_version"], r"^v\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
