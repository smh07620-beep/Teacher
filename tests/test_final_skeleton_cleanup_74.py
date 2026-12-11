from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FinalSkeletonCleanup74Tests(unittest.TestCase):
    def source(self, path):
        return ROOT.joinpath(path).read_text(encoding="utf-8")



    def test_teaching_css_is_retired_and_learner_css_owns_classes(self):
        self.assertFalse(ROOT.joinpath('static/teaching.css').exists())
        learner = self.source('static/learner.css')
        self.assertIn('.teaching-welcome', learner)
        self.assertIn('.teaching-plan', learner)


    def test_completed_backend_features_have_canonical_frontend_consumers(self):
        actions = self.source('static/admin-question-actions.js')
        workspace = self.source('static/workspace-shell-70.js')
        self.assertIn('/api/quiz-questions/batch-delete', actions)
        self.assertIn('/api/security/status', workspace)
        self.assertIn('security-status-70', workspace)

    def test_review_links_wrap_canonical_question_payload_owner(self):
        review = self.source('static/review-links-66.js')
        frontend = self.source('teacher_app/frontend/assets.py')
        # 2026-10-17: the payload owner asks review-links for the review source.
        self.assertIn('window.TeacherReviewSource = Object.freeze', review)
        self.assertIn('window.TeacherReviewSource?.apply?.(payload,qId)', self.source('static/admin-question-actions.js'))
        self.assertNotIn('adminPayloadFromQuestionEditor', review)
        self.assertGreater(frontend.index('/review-links-66.js'), frontend.index('/admin-question-actions.js'))



if __name__ == '__main__':
    unittest.main()
