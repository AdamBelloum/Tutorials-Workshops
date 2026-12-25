"""docs/README.md is the single entry point: it links to every document."""
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "docs/README.md"
# One line in the index covers all exercise texts; the role notes are inherited.
NOT_LISTED = re.compile(r"workshop_assets/hpc/(MPI|OpenMP)/exercises/|roles/|docs/README\.md$")


def anchors(path):
    """The heading links that GitHub makes."""
    headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
    return {re.sub(r"[^\w\- ]", "", text.lower()).strip().replace(" ", "-") for text in headings}


class DocumentationIndexTests(unittest.TestCase):
    def setUp(self):
        found = re.findall(r"\]\((?:<([^>]+)>|([^)\s]+))\)", INDEX.read_text(encoding="utf-8"))
        self.links = [(a or b).partition("#") for a, b in found]

    def test_every_link_works(self):
        for target, _, anchor in self.links:
            with self.subTest(target=target, anchor=anchor):
                path = INDEX.parent / target
                self.assertTrue(path.is_file())
                if anchor:
                    self.assertIn(anchor, anchors(path))

    def test_every_document_is_listed(self):
        listed = {(INDEX.parent / target).resolve() for target, _, _ in self.links}
        tracked = subprocess.run(["git", "ls-files", "-z", "*.md", "*.pdf"], cwd=ROOT,
                                 check=True, capture_output=True, text=True).stdout
        missing = [name for name in tracked.split("\0")
                   if name and not NOT_LISTED.match(name) and (ROOT / name).resolve() not in listed]
        self.assertEqual(missing, [], "Add these documents to docs/README.md")

    def test_the_main_readme_points_to_the_index(self):
        self.assertIn("(docs/README.md)", (ROOT / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
