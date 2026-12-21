"""Every Helm chart the platform installs is pinned to a version (audit M3).

An unpinned `helm upgrade --install` pulls whatever the chart repository
offers at that moment, so a deploy or reconcile could silently upgrade a
chart, even across a major version, and change resource naming that reset
and prepare rely on (M4).
"""
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
SEARCH_DIRS = ("roles", "playbooks", "scripts")
DEFAULTS = yaml.safe_load((ROOT / "roles/k8s_apps/defaults/main.yml").read_text())
VERSION_VAR = {
    "jupyterhub/jupyterhub": "jupyterhub_chart_version",
    "jetstack/cert-manager": "cert_manager_chart_version",
}


def helm_installs():
    """Yield (file, chart, command) for every `helm upgrade --install` / `helm install`."""
    for top in SEARCH_DIRS:
        for path in sorted((ROOT / top).rglob("*")):
            if not path.is_file() or path.suffix not in (".yml", ".yaml", ".sh", ".j2"):
                continue
            text = path.read_text(errors="replace")
            # Join backslash-continued lines so each command is one string.
            joined = re.sub(r"\\\n", " ", text)
            for line in joined.splitlines():
                m = re.search(r"\bhelm\s+(?:upgrade\s+--install|install)\s+\S+\s+(\S+)", line)
                if m:
                    yield path.relative_to(ROOT), m.group(1), line


class HelmChartPinningTests(unittest.TestCase):
    def test_installs_are_found(self):
        charts = {chart for _, chart, _ in helm_installs()}
        self.assertEqual(charts, set(VERSION_VAR), "new chart installed: add it here and pin it")

    def test_every_install_passes_its_pinned_version(self):
        for path, chart, command in helm_installs():
            with self.subTest(file=str(path), chart=chart):
                var = VERSION_VAR[chart]
                self.assertRegex(command, r"--version\s+\{\{\s*" + var + r"\b",
                                 f"{path}: {chart} must be installed with --version {{{{ {var} }}}}")
                self.assertNotIn("{% if", command, f"{path}: --version must not be conditional")

    def test_versions_have_fixed_role_defaults(self):
        for var in VERSION_VAR.values():
            with self.subTest(var=var):
                value = str(DEFAULTS.get(var, ""))
                self.assertRegex(value, r"^v?\d+\.\d+\.\d+$", f"{var} needs an exact default version")

    def test_cert_manager_uses_crds_enabled(self):
        for path, chart, command in helm_installs():
            if chart == "jetstack/cert-manager":
                with self.subTest(file=str(path)):
                    self.assertNotIn("installCRDs", command, "installCRDs is deprecated")
                    self.assertIn("--set crds.enabled=true", command)


if __name__ == "__main__":
    unittest.main()
