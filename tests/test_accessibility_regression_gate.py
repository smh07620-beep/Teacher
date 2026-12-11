import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class AccessibilityRegressionGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = ROOT.joinpath("tests", "playwright", "accessibility-regression.spec.js").read_text(encoding="utf-8")
        cls.workflow = ROOT.joinpath(".github", "workflows", "playwright-ui-checks.yml").read_text(encoding="utf-8")
        cls.home = ROOT.joinpath("static", "index.html").read_text(encoding="utf-8")
        cls.internal = (ROOT.joinpath("static", "area-internal.html").read_text(encoding="utf-8") if ROOT.joinpath("static", "area-internal.html").exists() else "")
        cls.pgy = (ROOT.joinpath("static", "area-pgy.html").read_text(encoding="utf-8") if ROOT.joinpath("static", "area-pgy.html").exists() else "")
        cls.system = ROOT.joinpath("static", "system.html").read_text(encoding="utf-8")

    def test_ci_runs_accessibility_browser_gate(self):
        self.assertIn("Run accessibility browser regressions", self.workflow)
        self.assertIn("tests/playwright/accessibility-regression.spec.js", self.workflow)
        self.assertIn("--workers=1", self.workflow)

    def test_browser_gate_covers_core_regressions(self):
        for token in (
            "missing html[lang]",
            "duplicate #",
            "missing alt attribute",
            "positive tabindex",
            "has no accessible name",
            "aria-hidden:",
            "horizontal overflow",
            "keyboard focus remains visible",
            "name menu is keyboard-operable",
        ):
            self.assertIn(token, self.spec)
        for path in ("/", "/g/grpBio?area=internal", "/system?area=internal&group=grpBio&module=materials"):
            self.assertIn(path, self.spec)



    def test_resource_search_input_has_programmatic_label(self):
        self.assertIn('label for="resource-search-input"', self.system)
        self.assertIn('id="resource-search-input"', self.system)


if __name__ == "__main__":
    unittest.main()
