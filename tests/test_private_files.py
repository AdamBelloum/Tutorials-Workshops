"""Backup and restore of the private files, with a local "GitHub"."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "correct-horse-9"
STUDENT_WORK = Path("workshop_assets", "x", "assessment", "submissions", "s.ipynb")


class PrivateFilesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.remote = self.base / "remote.git"
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote))
        self.old = self.machine("old")
        self.clone(self.old)
        self.write(self.old / "repo/secrets/a b.password", "SECRETMARK")
        self.write(self.old / "repo/inventories/workshop/tier2/hosts.ini", "hosts")
        self.write(self.old / "repo" / STUDENT_WORK, "student")
        self.write(self.old / "home/.ssh/id_ed25519", "key")
        self.write(self.old / "home/notes.md", "notes")
        self.write(self.old / "private/private-files/extra-files", "# more\nhome notes.md\n")

    def git(self, *arguments):
        return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True).stdout

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o600)

    def machine(self, name):
        """A machine with its own home folder and clone."""
        machine = self.base / name
        for folder in ("scripts/admin", "scripts/lib", "workshop_assets"):
            (machine / "repo" / folder).mkdir(parents=True)
        for script in ("scripts/admin/private-files.sh", "scripts/admin/admin-main.sh",
                       "scripts/lib/ui.sh"):
            shutil.copy2(ROOT / script, machine / "repo" / script)
        (machine / "home").mkdir()
        return machine

    def clone(self, machine):
        self.git("clone", "-q", str(self.remote), str(machine / "private"))

    def run_script(self, machine, typed, *arguments, script="private-files.sh"):
        environment = dict(
            os.environ, HOME=str(machine / "home"),
            DIGITAFRICA_ASSESSMENTS_REPO=str(machine / "private"),
            GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.org",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.org")
        return subprocess.run(
            ["bash", str(machine / "repo/scripts/admin" / script), *arguments],
            input=typed, env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=60)

    def commits(self):
        return int(self.git("-C", str(self.remote), "rev-list", "--count", "main"))

    def test_backup_and_restore_on_a_new_machine(self):
        result = self.run_script(self.old, f"y\n{PASSWORD}\n{PASSWORD}\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("BACKUP COMPLETE", result.stdout)
        stored = b"".join(p.read_bytes() for p in (self.old / "private/private-files").glob("*.enc"))
        self.assertNotIn(b"SECRETMARK", stored)

        # The second time: no password, and no new commit without changes.
        again = self.run_script(self.old, "y\n")
        self.assertEqual(again.returncode, 0, again.stdout)
        self.assertIn("Nothing new to store", again.stdout)
        self.assertEqual(self.commits(), 1)
        self.write(self.old / "repo/secrets/new", "x")
        self.run_script(self.old, "y\n")
        self.assertEqual(self.commits(), 2)

        # A new machine: clones the private repository, wrong password first.
        new = self.machine("new")
        self.write(new / "home/.ssh/id_ed25519", "my own key")
        result = self.run_script(new, f"n\ny\n{self.remote}\n1\nwrong-password\n{PASSWORD}\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("RESTORE COMPLETE", result.stdout)
        secret = new / "repo/secrets/a b.password"
        self.assertEqual(secret.read_text(), "SECRETMARK")
        self.assertEqual(secret.stat().st_mode & 0o077, 0)
        self.assertEqual((new / "home/notes.md").read_text(), "notes")
        self.assertEqual((new / "home/.ssh/id_ed25519").read_text(), "my own key")
        self.assertIn("KEPT YOURS", result.stdout)
        self.assertFalse((new / "repo" / STUDENT_WORK).exists(), "student work was stored")

    def test_two_times_no_does_nothing(self):
        result = self.run_script(self.old, "n\nn\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Nothing was done", result.stdout)
        self.assertFalse((self.old / "repo/secrets/private-files.password").exists())

    def test_a_backup_that_is_not_sent_is_reported(self):
        self.run_script(self.old, f"y\n{PASSWORD}\n{PASSWORD}\n")
        self.write(self.old / "repo/secrets/new", "x")
        hook = self.remote / "hooks/pre-receive"
        self.write(hook, "#!/bin/sh\nexit 1\n")
        hook.chmod(0o700)
        result = self.run_script(self.old, "y\n")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertNotIn("BACKUP COMPLETE", result.stdout)
        # The next backup sends it, although nothing changed.
        hook.unlink()
        self.assertIn("BACKUP COMPLETE", self.run_script(self.old, "y\n").stdout)
        self.assertEqual(self.commits(), 2)

    def test_a_public_repository_is_refused(self):
        self.git("-C", str(self.old / "private"), "remote", "set-url", "origin",
                 "git@github.com:somebody/open.git")
        tools = self.base / "bin"
        self.write(tools / "curl", "#!/bin/sh\nprintf 200\n")
        (tools / "curl").chmod(0o700)
        path = os.environ["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        os.environ["PATH"] = f"{tools}:{path}"
        result = self.run_script(self.old, "y\n")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("PUBLIC", result.stdout)

    def test_the_administrator_menu_offers_it_and_continues(self):
        result = self.run_script(self.old, "5\nn\nn\n0\n", script="admin-main.sh")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Back up or restore private files", result.stdout)
        self.assertIn("Nothing was done", result.stdout)
        self.assertIn("Exiting", result.stdout)


if __name__ == "__main__":
    unittest.main()
