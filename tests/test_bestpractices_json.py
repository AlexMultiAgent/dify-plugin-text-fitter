"""Checks on .bestpractices.json, the OpenSSF Best Practices self-attestation.

The badge app reads this file from the repository root and uses it to fill
in the edit form for the project entry. It is the reviewable record of the
answers behind the badge, so it has to stay in step with the repository:
a justification that points at a file or a workflow that has since moved
would make the attestation wrong.

The rules below are a snapshot of the badge app's active Passing (level "0")
and Silver (level "1") criteria, taken from ``criteria/criteria.yml`` in
``ossf/best-practices-badge`` at commit
``880f1cb943a815f4418980391360d47e707321fa``. Refresh it when the badge app
changes its criteria.
"""

import json
import re
import unittest
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = REPO_ROOT / ".bestpractices.json"

METADATA_FIELDS = {
    "name",
    "description",
    "license",
    "implementation_languages",
    "homepage_url",
    "repo_url",
}

# criterion name -> {level: (category, na_allowed, met_url_required)}
CRITERIA_LEVELS = {
    "access_continuity": {"1": ("MUST", False, True)},
    "accessibility_best_practices": {"1": ("SHOULD", True, False)},
    "achieve_passing": {"1": ("MUST", False, False)},
    "assurance_case": {"1": ("MUST", False, True)},
    "automated_integration_testing": {"1": ("MUST", False, False)},
    "build": {"0": ("MUST", True, False)},
    "build_common_tools": {"0": ("SUGGESTED", True, False)},
    "build_floss_tools": {"0": ("SHOULD", True, False)},
    "build_non_recursive": {"1": ("MUST", True, False)},
    "build_preserve_debug": {"1": ("SHOULD", True, False)},
    "build_repeatable": {"1": ("MUST", True, False)},
    "build_standard_variables": {"1": ("MUST", True, False)},
    "bus_factor": {"1": ("SHOULD", False, True)},
    "code_of_conduct": {"1": ("MUST", False, True)},
    "coding_standards": {"1": ("MUST", True, True)},
    "coding_standards_enforced": {"1": ("MUST", True, False)},
    "contribution": {"0": ("MUST", False, True)},
    "contribution_requirements": {
        "0": ("SHOULD", False, True),
        "1": ("MUST", False, True),
    },
    "crypto_algorithm_agility": {"1": ("SHOULD", True, False)},
    "crypto_call": {"0": ("SHOULD", True, False)},
    "crypto_certificate_verification": {"1": ("MUST", True, False)},
    "crypto_credential_agility": {"1": ("MUST", True, False)},
    "crypto_floss": {"0": ("MUST", True, False)},
    "crypto_keylength": {"0": ("MUST", True, False)},
    "crypto_password_storage": {"0": ("MUST", True, False)},
    "crypto_pfs": {"0": ("SHOULD", True, False)},
    "crypto_published": {"0": ("MUST", True, False)},
    "crypto_random": {"0": ("MUST", True, False)},
    "crypto_tls12": {"1": ("SHOULD", True, False)},
    "crypto_used_network": {"1": ("SHOULD", True, False)},
    "crypto_verification_private": {"1": ("MUST", True, False)},
    "crypto_weaknesses": {"0": ("SHOULD", True, False), "1": ("MUST", True, False)},
    "crypto_working": {"0": ("MUST", True, False)},
    "dco": {"1": ("SHOULD", False, True)},
    "delivery_mitm": {"0": ("MUST", False, False)},
    "delivery_unsigned": {"0": ("MUST", False, False)},
    "dependency_monitoring": {"1": ("MUST", True, False)},
    "description_good": {"0": ("MUST", False, False)},
    "discussion": {"0": ("MUST", False, False)},
    "documentation_achievements": {"1": ("MUST", False, True)},
    "documentation_architecture": {"1": ("MUST", True, True)},
    "documentation_basics": {"0": ("MUST", True, False)},
    "documentation_current": {"1": ("MUST", True, False)},
    "documentation_interface": {"0": ("MUST", True, False)},
    "documentation_quick_start": {"1": ("MUST", True, True)},
    "documentation_roadmap": {"1": ("MUST", False, True)},
    "documentation_security": {"1": ("MUST", True, True)},
    "dynamic_analysis": {"0": ("SUGGESTED", False, False)},
    "dynamic_analysis_enable_assertions": {"0": ("SUGGESTED", False, False)},
    "dynamic_analysis_fixed": {"0": ("MUST", True, False)},
    "dynamic_analysis_unsafe": {
        "0": ("SUGGESTED", True, False),
        "1": ("MUST", True, False),
    },
    "english": {"0": ("SHOULD", False, False)},
    "enhancement_responses": {"0": ("SHOULD", False, False)},
    "external_dependencies": {"1": ("MUST", True, True)},
    "floss_license": {"0": ("MUST", False, False)},
    "floss_license_osi": {"0": ("SUGGESTED", False, False)},
    "governance": {"1": ("MUST", False, True)},
    "hardening": {"1": ("SHOULD", True, False)},
    "implement_secure_design": {"1": ("MUST", True, False)},
    "input_validation": {"1": ("MUST", True, False)},
    "installation_common": {"1": ("MUST", True, False)},
    "installation_development_quick": {"1": ("MUST", True, False)},
    "installation_standard_variables": {"1": ("MUST", True, False)},
    "interact": {"0": ("MUST", False, False)},
    "interfaces_current": {"1": ("SHOULD", True, False)},
    "internationalization": {"1": ("SHOULD", True, False)},
    "know_common_errors": {"0": ("MUST", False, False)},
    "know_secure_design": {"0": ("MUST", False, False)},
    "license_location": {"0": ("MUST", False, True)},
    "maintained": {"0": ("MUST", False, False)},
    "maintenance_or_update": {"1": ("MUST", True, False)},
    "no_leaked_credentials": {"0": ("MUST", False, False)},
    "regression_tests_added50": {"1": ("MUST", True, False)},
    "release_notes": {"0": ("MUST", True, True)},
    "release_notes_vulns": {"0": ("MUST", True, False)},
    "repo_distributed": {"0": ("SUGGESTED", False, False)},
    "repo_interim": {"0": ("MUST", False, False)},
    "repo_public": {"0": ("MUST", False, False)},
    "repo_track": {"0": ("MUST", False, False)},
    "report_archive": {"0": ("MUST", False, True)},
    "report_process": {"0": ("MUST", False, True)},
    "report_responses": {"0": ("MUST", False, False)},
    "report_tracker": {"0": ("SHOULD", False, False), "1": ("MUST", True, False)},
    "roles_responsibilities": {"1": ("MUST", False, True)},
    "signed_releases": {"1": ("MUST", True, False)},
    "sites_https": {"0": ("MUST", False, False)},
    "sites_password_security": {"1": ("MUST", True, False)},
    "static_analysis": {"0": ("MUST", True, False)},
    "static_analysis_common_vulnerabilities": {
        "0": ("SUGGESTED", True, False),
        "1": ("MUST", True, False),
    },
    "static_analysis_fixed": {"0": ("MUST", True, False)},
    "static_analysis_often": {"0": ("SUGGESTED", True, False)},
    "test": {"0": ("MUST", False, False)},
    "test_continuous_integration": {"0": ("SUGGESTED", False, False)},
    "test_invocation": {"0": ("SHOULD", False, False)},
    "test_most": {"0": ("SUGGESTED", False, False)},
    "test_policy": {"0": ("MUST", False, False)},
    "test_policy_mandated": {"1": ("MUST", True, False)},
    "test_statement_coverage80": {"1": ("MUST", True, False)},
    "tests_are_added": {"0": ("MUST", False, False)},
    "tests_documented_added": {
        "0": ("SUGGESTED", False, False),
        "1": ("MUST", True, False),
    },
    "updateable_reused_components": {"1": ("MUST", True, False)},
    "version_semver": {"0": ("SUGGESTED", False, False)},
    "version_tags": {"0": ("SUGGESTED", False, False)},
    "version_tags_signed": {"1": ("SUGGESTED", False, False)},
    "version_unique": {"0": ("MUST", False, False)},
    "vulnerabilities_critical_fixed": {"0": ("SHOULD", False, False)},
    "vulnerabilities_fixed_60_days": {"0": ("MUST", False, False)},
    "vulnerability_report_credit": {"1": ("MUST", True, True)},
    "vulnerability_report_private": {"0": ("MUST", True, True)},
    "vulnerability_report_process": {"0": ("MUST", False, True)},
    "vulnerability_report_response": {"0": ("MUST", True, False)},
    "vulnerability_response_process": {"1": ("MUST", False, True)},
    "warnings": {"0": ("MUST", True, False)},
    "warnings_fixed": {"0": ("MUST", True, False)},
    "warnings_strict": {"0": ("SUGGESTED", True, False), "1": ("MUST", True, False)},
}

VALID_STATUSES = {"Met", "Unmet", "N/A", "?"}

# A justification must point somewhere for the criteria that ask for a URL.
URL_PATTERN = re.compile(r"https?://[^/. ]+\.[^ ]")

# Paths inside the repository that a justification may refer to.
BLOB_URL_PATTERN = re.compile(
    r"^https://github\.com/[^/]+/[^/]+/(blob|tree)/main/(?P<path>[^#?]+)"
)


def _heading_slugs(text: str) -> set[str]:
    """Approximate GitHub's Markdown heading anchors for verification."""
    slugs = set()
    for line in text.splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*$", line)
        if not match:
            continue
        title = match.group(1).lower()
        slug = re.sub(r"[^\w\- ]", "", title, flags=re.UNICODE)
        slugs.add(slug.replace(" ", "-"))
    return slugs


class BestPracticesJsonTests(unittest.TestCase):
    """The self-attestation must stay valid and must stay in step with the repo."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    def test_file_is_a_flat_object_of_strings(self):
        for key, value in self.data.items():
            with self.subTest(key=key):
                self.assertIsInstance(key, str)
                self.assertIsInstance(value, str)

    def test_every_passing_and_silver_criterion_is_answered(self):
        for key in CRITERIA_LEVELS:
            with self.subTest(criterion=key):
                self.assertIn(key + "_status", self.data)
                self.assertIn(key + "_justification", self.data)

    def test_no_unknown_fields(self):
        known = METADATA_FIELDS | {
            key + suffix
            for key in CRITERIA_LEVELS
            for suffix in ("_status", "_justification")
        }
        self.assertEqual(set(self.data) - known, set())

    def test_metadata_fields_are_filled_in(self):
        for field in METADATA_FIELDS:
            with self.subTest(field=field):
                self.assertTrue(self.data[field].strip())

    def test_statuses_are_valid(self):
        for key in CRITERIA_LEVELS:
            with self.subTest(criterion=key):
                self.assertIn(self.data[key + "_status"], VALID_STATUSES)

    def test_na_is_only_used_where_every_level_allows_it(self):
        """Rails validates a column against every level it appears in."""
        for key, levels in CRITERIA_LEVELS.items():
            if self.data[key + "_status"] == "N/A":
                with self.subTest(criterion=key):
                    self.assertTrue(
                        all(na for _cat, na, _url in levels.values()),
                        "N/A is not allowed in every level this criterion appears in",
                    )
                    self.assertTrue(self.data[key + "_justification"].strip())

    def test_met_criteria_that_need_a_url_have_one(self):
        for key, levels in CRITERIA_LEVELS.items():
            url_required = any(url for _cat, _na, url in levels.values())
            if url_required and self.data[key + "_status"] == "Met":
                with self.subTest(criterion=key):
                    self.assertRegex(self.data[key + "_justification"], URL_PATTERN)

    def test_unmet_should_criteria_explain_themselves(self):
        for key, levels in CRITERIA_LEVELS.items():
            has_should = any(cat == "SHOULD" for cat, _na, _url in levels.values())
            if has_should and self.data[key + "_status"] == "Unmet":
                with self.subTest(criterion=key):
                    self.assertGreaterEqual(len(self.data[key + "_justification"]), 5)

    def test_must_criteria_are_met_or_not_applicable(self):
        for key, levels in CRITERIA_LEVELS.items():
            if any(cat == "MUST" for cat, _na, _url in levels.values()):
                with self.subTest(criterion=key):
                    self.assertIn(self.data[key + "_status"], {"Met", "N/A"})

    def test_badge_app_enough_logic_yields_100_percent_for_both_levels(self):
        """Replicate badge-app get_criterion_result and WHAT_IS_ENOUGH."""

        def enough(key: str, level: str) -> bool:
            category = CRITERIA_LEVELS[key][level][0]
            status = self.data[key + "_status"]
            justification = self.data[key + "_justification"]
            url_required = CRITERIA_LEVELS[key][level][2]
            if status == "Met":
                return not (url_required and not URL_PATTERN.search(justification))
            if status == "Unmet":
                if category == "SUGGESTED":
                    return True
                return category == "SHOULD" and (
                    len(justification) >= 5 and not justification.startswith("// ")
                )
            return status == "N/A"

        for level, expected_count in (("0", 67), ("1", 55)):
            active = [key for key, levels in CRITERIA_LEVELS.items() if level in levels]
            self.assertEqual(len(active), expected_count)
            unmet = [key for key in active if not enough(key, level)]
            self.assertEqual(unmet, [], f"level {level} not at 100%: {unmet}")

    def test_referenced_repository_files_and_anchors_exist(self):
        """A justification must not point at a file or section that moved."""
        for key in CRITERIA_LEVELS:
            justification = self.data[key + "_justification"]
            for raw_url in re.findall(r"https?://\S+", justification):
                url = raw_url.rstrip(".,;")
                match = BLOB_URL_PATTERN.match(url)
                if match:
                    rel_path = match.group("path")
                    target = REPO_ROOT / rel_path
                    with self.subTest(criterion=key, path=rel_path):
                        self.assertTrue(
                            target.exists(),
                            f"{rel_path} is referenced but missing",
                        )
                    fragment = urlparse(url).fragment
                    if fragment and target.is_file() and target.suffix == ".md":
                        with self.subTest(criterion=key, anchor=fragment):
                            self.assertIn(
                                fragment,
                                _heading_slugs(target.read_text(encoding="utf-8")),
                                f"{rel_path} has no heading matching #{fragment}",
                            )

    def test_the_repository_url_is_the_one_scorecard_queries(self):
        """Scorecard looks the entry up by exactly this URL."""
        expected = "https://github.com/AlexMultiAgent/dify-plugin-text-fitter"
        self.assertEqual(self.data["repo_url"], expected)
        self.assertEqual(self.data["homepage_url"], expected)
        self.assertEqual(
            urlparse(self.data["repo_url"]).path,
            "/AlexMultiAgent/dify-plugin-text-fitter",
        )


if __name__ == "__main__":
    unittest.main()
