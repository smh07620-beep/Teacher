import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


class PortalInformationArchitecture73Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = ROOT.joinpath('static', 'index.html').read_text(encoding='utf-8')
        cls.internal = ROOT.joinpath('static', 'area-internal.html').read_text(encoding='utf-8')
        cls.navigation = ROOT.joinpath('static', 'portal-navigation-73.js').read_text(encoding='utf-8')
        cls.frontend = ROOT.joinpath('pgy_frontend.py').read_text(encoding='utf-8')
        cls.workflow = ROOT.joinpath('.github', 'workflows', 'phase3-pgy-checks.yml').read_text(encoding='utf-8')

    # 2026-12 redesign: test_home_is_task_first_dashboard_not_duplicate_management_surface described the old home page; see tests/test_learner_pages_20261209.py
    def test_internal_area_is_selection_surface_only(self):
        self.assertIn('依組別學習', self.internal)
        self.assertIn('選擇專業組別', self.internal)
        self.assertIn('院內課程', self.internal)
        self.assertNotIn('class="v575-manage-direct"', self.internal)
        self.assertNotIn('>PGY 專區<', self.internal)
        self.assertNotIn('href="/#pending-exams"', self.internal)
        self.assertIn('/g/grpBio?area=internal', self.internal)  # 2026-12: new group page

    def test_navigation_convergence_is_one_shot_and_has_no_observer(self):
        self.assertIn("if(document.readyState==='loading')", self.navigation)
        self.assertIn("normalizePublicPortal", self.navigation)
        self.assertIn("normalizeSystem", self.navigation)
        self.assertNotIn("data-portal73-area-link", self.navigation)  # breadcrumb owns the area link
        self.assertNotIn('new MutationObserver', self.navigation)
        self.assertNotIn("setInterval", self.navigation)

    def test_navigation_asset_is_composed_and_syntax_checked(self):
        from pgy_frontend import ASSET_MANIFEST
        self.assertIn('/portal-navigation-73.js', ASSET_MANIFEST['portal']['body'])
        self.assertIn("find static -type f -name '*.js'", self.workflow)


if __name__ == '__main__':
    unittest.main()
