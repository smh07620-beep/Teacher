import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


class HomeDashboardRefresh681Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = ROOT.joinpath("static", "index.html").read_text(encoding="utf-8")
        cls.css = ROOT.joinpath("static", "portal.css").read_text(encoding="utf-8")
        cls.runtime = ROOT.joinpath("static", "portal-v56.js").read_text(encoding="utf-8")
        cls.todo = ROOT.joinpath("static", "learner-todo.js").read_text(encoding="utf-8")

    # 2026-12 redesign: test_home_header_is_intentionally_minimal described the old home page; see tests/test_learner_pages_20261209.py
    # 2026-12 redesign: test_home_has_three_summary_cards_and_contextual_announcement_strip described the old home page; see tests/test_learner_pages_20261209.py
    # 2026-12 redesign: test_progress_card_is_real_area_aware_training_progress_entry described the old home page; see tests/test_learner_pages_20261209.py
    # 2026-12 redesign: test_learning_centres_keep_all_six_canonical_links described the old home page; see tests/test_learner_pages_20261209.py
    def test_home_progress_and_todo_use_canonical_command_center_sources(self):
        self.assertIn("/api/training-command-center/progress", self.runtime)
        self.assertNotIn("/api/dashboard/me", self.runtime)
        self.assertNotIn("renderPendingExams(", self.runtime)
        self.assertNotIn("v681-home-todo-count", self.runtime)
        self.assertNotIn("v561-progress-percent", self.runtime)
        self.assertIn("/api/training-command-center", self.todo)
        self.assertIn("v681-home-todo-count", self.todo)
        self.assertIn("v681-home-materials-pending", self.todo)
        self.assertIn("v681-home-exams-pending", self.todo)
        self.assertNotIn("setTimeout(load,800)", self.todo)

    # 2026-12 redesign: test_visual_refresh_is_home_scoped described the old home page; see tests/test_learner_pages_20261209.py
if __name__ == '__main__':
    unittest.main()
