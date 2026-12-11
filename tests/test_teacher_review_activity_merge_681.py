import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class TeacherReviewActivityMergeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = ROOT.joinpath("static", "system.html").read_text(encoding="utf-8")
        cls.people = ""


    def test_teacher_activity_is_compact_and_recent_people_are_collapsible(self):
        self.assertIn('id="teacher-activity-details"', self.html)
        self.assertIn('查看近期受評人員', self.html)
        self.assertIn('class="grid grid-cols-3 gap-2 mt-3"', self.html)
        self.assertIn('renderAdminTable()', self.html)



if __name__ == "__main__":
    unittest.main()
