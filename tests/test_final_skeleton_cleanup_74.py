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

    def test_obsolete_backend_routes_are_physically_retired(self):
        app = self.source('app.py')
        smart = self.source('smart_learning_67.py')
        for route in ('/api/groups', '/api/training-areas', '/api/admin/background-jobs/status'):
            self.assertNotIn(route, app)
        for route in ('/api/docx-atlas-preview/', '/api/learning-analytics', '/api/media-processing/capability'):
            self.assertNotIn(route, smart)
        self.assertNotIn('def preview_docx_atlas(', smart)
        self.assertIn('preview_docx_atlas,', smart)
        self.assertIn('def preview_docx_atlas(', self.source('teacher_app/learning/content.py'))
        self.assertIn('/api/atlas/import-docx/', self.source('teacher_app/atlas/routes.py'))
        self.assertIn('/api/training-command-center/learning-analytics', self.source('teacher_app/command_center/routes.py'))
        self.assertIn('/api/material-jobs', self.source('teacher_app/materials/job_routes.py'))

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

    def test_legacy_admin_ownership_moved_to_canonical_modules(self):
        legacy = self.source('static/system-admin.js')
        owners = {
            'static/admin-course-material.js': 'renderAdminCourseMaterialHub',
            'static/admin-question-bank.js': 'quizCategoryCardHTML',
            'static/admin-people.js': 'renderAdminUserAccounts',
            'static/admin-system.js': 'renderAdminSystemStatus',
            'static/admin-exam-settings.js': 'difficultyLabel',
            'static/admin-results-export.js': 'exportRecordToWord',
            'static/learner-result-chart.js': 'renderCategoryChart',
            'static/learner-exam-controls.js': 'resetCurrentQuiz',
        }
        for path, symbol in owners.items():
            self.assertIn(symbol, self.source(path))
            self.assertNotIn(f'function {symbol}(', legacy)
        self.assertNotIn('getAdminKey', legacy)
        self.assertNotIn('X-Admin-Key', legacy)
        self.assertNotIn('cachedTemplateBuffer', legacy)
        self.assertNotIn('pendingExportRecordIndex', legacy)
        self.assertNotIn('pendingDocTemplateUploadGroup', legacy)


if __name__ == '__main__':
    unittest.main()
