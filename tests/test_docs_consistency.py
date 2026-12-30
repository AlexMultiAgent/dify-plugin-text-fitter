"""Documentation stays consistent with the shipped version and file layout.

Supports the Silver documentation_current criterion: docs that drift from
the release manifest or point at deleted files are defects and fail CI here.
"""

import re
import tomllib
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent

MARKDOWN_FILES = [
    "README.md",
    "SECURITY.md",
    "GOVERNANCE.md",
    "CODE_OF_CONDUCT.md",
    "CLAUDE.md",
    "docs/README.md",
    "docs/architecture.md",
    "docs/assurance-case.md",
    "docs/roadmap.md",
]


def _heading_slugs(text: str) -> set[str]:
    slugs = set()
    for line in text.splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*$", line)
        if not match:
            continue
        title = match.group(1).lower()
        slug = re.sub(r"[^\w\- ]", "", title, flags=re.UNICODE)
        slugs.add(slug.replace(" ", "-"))
    return slugs


class DocumentationConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = yaml.safe_load(
            (REPO_ROOT / "manifest.yaml").read_text(encoding="utf-8")
        )
        cls.version = cls.manifest["version"]
        cls.pyproject = tomllib.loads(
            (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        )

    def test_version_fields_agree(self):
        self.assertEqual(self.manifest["meta"]["version"], self.version)
        self.assertEqual(self.pyproject["project"]["version"], self.version)

    def test_architecture_doc_names_current_version(self):
        text = (REPO_ROOT / "docs/architecture.md").read_text(encoding="utf-8")
        self.assertIn(f"Text Fitter `{self.version}`", text)

    def test_security_md_supported_versions_table(self):
        text = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
        self.assertRegex(text, rf"\| {re.escape(self.version)}\s+\|")
        self.assertIn(f"| < {self.version} |", text)

    def test_readme_package_examples_and_changelog_match_version(self):
        text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"dist/text_fitter-{self.version}.difypkg", text)
        self.assertIn(f"### {self.version}", text)
        stale = set(re.findall(r"text_fitter-(\d+\.\d+\.\d+)\.difypkg", text)) - {
            self.version
        }
        self.assertEqual(stale, set())

    def test_relative_markdown_links_resolve(self):
        link_pattern = re.compile(r"\]\(([^)\s]+)\)")
        for rel_file in MARKDOWN_FILES:
            path = REPO_ROOT / rel_file
            self.assertTrue(path.is_file(), f"{rel_file} is missing")
            text = path.read_text(encoding="utf-8")
            for target in link_pattern.findall(text):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                target = target.strip("<>")
                rel_target, _, fragment = target.partition("#")
                resolved = (
                    (path.parent / rel_target).resolve()
                    if rel_target
                    else path.resolve()
                )
                with self.subTest(file=rel_file, link=target):
                    self.assertTrue(resolved.exists(), f"{target} does not exist")
                    if fragment and resolved.suffix == ".md":
                        slugs = _heading_slugs(resolved.read_text(encoding="utf-8"))
                        self.assertIn(fragment, slugs)


if __name__ == "__main__":
    unittest.main()
