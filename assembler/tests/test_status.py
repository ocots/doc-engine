"""Tests of the status of a build (assembler/status.py)."""

import unittest

from assembler.status import compute, stage_of

STAGES = {
    "links": {"rules": "https://example.org/v{conventions}/RULES.md"},
    "stage": {
        "development": {"label": "Development build", "text": "Not released."},
        "working": {"label": "Working version", "text": "Partly reviewed."},
        "reviewed": {"label": "Reviewed version", "text": "Reviewed."},
    },
}
META = {"conventions": "0.1.0"}


class TestStage(unittest.TestCase):
    def test_stages(self):
        self.assertEqual(stage_of(None), "development")
        self.assertEqual(stage_of("0.3.1"), "working")
        self.assertEqual(stage_of("1.0.0"), "reviewed")
        self.assertEqual(stage_of("2.4.0"), "reviewed")


class TestCompute(unittest.TestCase):
    def test_working_version(self):
        status, errors, warnings = compute(META, STAGES, "0.2.0", "v0.2.0", "0.1.0")
        self.assertEqual((errors, warnings), ([], []))
        self.assertEqual(status.stage, "working")
        self.assertIsNone(status.after)
        self.assertEqual(status.rules, "https://example.org/v0.1.0/RULES.md")
        self.assertEqual(status.markdown(),
                         "**Working version 0.2.0** · follows the [oresearchlab conventions "
                         "v0.1.0](https://example.org/v0.1.0/RULES.md) · Partly reviewed.")

    def test_development_build(self):
        status, errors, _ = compute(META, STAGES, None, "v0.2.0", "0.1.0")
        self.assertEqual(errors, [])
        self.assertTrue(status.markdown().startswith("**Development build** (after v0.2.0)"))
        status, _, _ = compute(META, STAGES, None, None, "0.1.0")
        self.assertIn("(no version released yet)", status.markdown())

    def test_missing_declaration_is_an_error(self):
        for meta in ({}, {"conventions": "v0.1"}, {"conventions": 1}):
            status, errors, _ = compute(meta, STAGES, None, None, "0.1.0")
            self.assertIsNone(status)
            self.assertEqual(len(errors), 1)

    def test_disagreement_warns_in_development_and_stops_a_release(self):
        _, errors, warnings = compute(META, STAGES, None, None, None)
        self.assertEqual(errors, [])
        self.assertIn("not on a version tag", warnings[0])
        _, errors, warnings = compute(META, STAGES, "0.2.0", None, "0.2.0")
        self.assertEqual(warnings, [])
        self.assertIn("is on v0.2.0", errors[0])


if __name__ == "__main__":
    unittest.main()
