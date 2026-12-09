import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]


class HomeRouting66Tests(
    unittest.TestCase
):
    def source(self, rel):
        return ROOT.joinpath(
            rel
        ).read_text(
            encoding="utf-8"
        )

    # 2026-12 redesign: test_pending_exam_links_preserve_area_group_and_exam_id described the old home page; see tests/test_learner_pages_20261209.py
    def test_exam_page_auto_opens_requested_exam(self):
        source = self.source(
            "static/system-exam.js"
        )

        self.assertIn(
            "get('examId')",
            source,
        )

        self.assertIn(
            "requestedCategory",
            source,
        )

        self.assertIn(
            "initialCategory",
            source,
        )

        self.assertIn(
            "switchDynamicCategory",
            source,
        )

        system_html = self.source(
            "static/system.html"
        )

        self.assertIn(
            "system-exam.js?v=8500",
            system_html,
        )

    # 2026-12 redesign: test_home_uses_short_ttl_cache_and_inflight_deduplication described the old home page; see tests/test_learner_pages_20261209.py
if __name__ == "__main__":
    unittest.main()
