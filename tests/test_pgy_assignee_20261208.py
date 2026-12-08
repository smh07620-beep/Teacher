import unittest
from unittest.mock import patch

from teacher_app.assessments import assignees
from teacher_app.command_center import course_tracking
from teacher_app.learning import assignment_service


class PgyAssigneeTests(unittest.TestCase):
    def test_pgy_is_a_valid_assignee_type(self):
        self.assertIn("pgy", assignment_service.ASSIGNEE_TYPES)
        self.assertEqual(assignees._norm({"type": "pgy"}), ("pgy", ""))

    def test_exam_pgy_rows_match_only_flagged_learners(self):
        rows = [{"type": "pgy", "key": ""}]
        self.assertTrue(assignees.matches({"username": "a", "pgyLearner": True}, rows))
        self.assertFalse(assignees.matches({"username": "b", "pgyLearner": False}, rows))

    def test_repository_receives_flag_only_for_pgy_learners(self):
        seen = []
        def fake(**kwargs):
            seen.append(kwargs)
            return []
        with patch("teacher_app.learning.assignment_repository.list_for_user", side_effect=fake), \
             patch("teacher_app.learning.access.preferred_learning_scope", return_value=("internal", "grpBio")):
            assignment_service.list_for_user({"username": "a", "pgyLearner": True})
            assignment_service.list_for_user({"username": "b", "pgyLearner": False})
        self.assertTrue(seen[0].get("pgy_learner"))
        self.assertNotIn("pgy_learner", seen[1])

    def test_tracking_expands_pgy_rows(self):
        accounts = [{"username": "a", "area": "internal", "group": "grpBio", "pgyLearner": True},
                    {"username": "b", "area": "pgy", "group": "grpBio", "pgyLearner": False}]
        out = course_tracking._expand_assignment({"assigneeType": "pgy"}, accounts)
        self.assertEqual([r["username"] for r in out], ["a"])


if __name__ == "__main__":
    unittest.main()
