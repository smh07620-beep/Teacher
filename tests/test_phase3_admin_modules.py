import unittest
from pathlib import Path

from pgy_frontend import ASSET_MANIFEST

ROOT = Path(__file__).parents[1]


class Phase3AdminModuleSplitTests(unittest.TestCase):
    @staticmethod
    def body_assets():
        return ASSET_MANIFEST["system"]["body"]

    def test_results_module_is_loaded_as_phase3_override(self):
        self.assertIn('/admin-results.js', self.body_assets())
        self.assertIn('/system-admin.js', ROOT.joinpath('static/system.html').read_text(encoding='utf-8'))

    def test_results_module_preserves_legacy_global_contracts(self):
        source = ROOT.joinpath('static/admin-results.js').read_text(encoding='utf-8')
        for name in ('openEssayReview', 'closeEssayReview', 'submitEssayReview'):
            self.assertIn(f'window.{name}', source)
        self.assertIn('/api/records/${encodeURIComponent(r.id)}/review', source)
        self.assertNotIn('X-Admin-Key', source)
        self.assertIn('renderAdminTable', source)

    def test_results_module_keeps_review_state_private(self):
        source = ROOT.joinpath('static/admin-results.js').read_text(encoding='utf-8')
        self.assertIn("'use strict'", source)
        self.assertIn('let currentReviewRecordIndex = null;', source)

    def test_course_material_module_is_loaded_after_results_override(self):
        frontend = self.body_assets()
        results_pos = frontend.index('/admin-results.js')
        course_pos = frontend.index('/admin-course-material.js')
        self.assertLess(results_pos, course_pos)

    def test_course_material_module_preserves_course_global_contracts(self):
        source = ROOT.joinpath('static/admin-course-material.js').read_text(encoding='utf-8')
        for name in ('adminCourseRowHTML','paintAdminCourses','optimisticInsertAdminCourse','renderAdminCourses','refreshAdminMaterialCourses','adminDeleteCourse','jumpToAdminQuiz'):
            self.assertIn(f'window.{name}', source)
        self.assertIn('/api/courses/admin?area=', source)
        self.assertIn("method:'DELETE'", source)
        self.assertNotIn('X-Admin-Key', source)
        self.assertIn('renderAdminCourseMaterialHub', source)

    def test_course_material_module_does_not_redefine_security_or_scope_policy(self):
        source = ROOT.joinpath('static/admin-course-material.js').read_text(encoding='utf-8')
        self.assertNotIn('getAdminKey', source)
        self.assertNotIn('professional_title', source)
        self.assertNotIn('responsibility_tags', source)
        self.assertNotIn('localStorage.setItem', source)
        self.assertNotIn('sessionStorage.setItem', source)





    def test_announcements_module_preserves_admin_global_contracts(self):
        source = ROOT.joinpath('static/admin-announcements.js').read_text(encoding='utf-8')
        for name in ('renderAdminAnnouncements','createAdminAnnouncement','toggleAdminAnnouncement','deleteAdminAnnouncement'):
            self.assertIn(f'window.{name}', source)
        self.assertIn('/api/announcements/admin', source)
        self.assertIn("method:editId?'PATCH':'POST'", source)
        self.assertIn("method:'PATCH'", source)
        self.assertIn("method:'DELETE'", source)
        self.assertNotIn('X-Admin-Key', source)

    def test_system_module_is_loaded_after_announcements_override(self):
        frontend = self.body_assets()
        announcements_pos = frontend.index('/admin-announcements.js')
        system_pos = frontend.index('/admin-system.js')
        self.assertLess(announcements_pos, system_pos)

    def test_system_module_preserves_storage_global_contracts(self):
        source = ROOT.joinpath('static/admin-system.js').read_text(encoding='utf-8')
        for name in ('renderStorageStatus','migrateLocalMaterialsToR2'):
            self.assertIn(f'window.{name}', source)
        self.assertIn('/api/storage-status', source)
        self.assertNotIn('/api/storage/migrate-to-mega', source)
        self.assertNotIn('/api/storage/migrate-to-gdrive', source)
        self.assertIn('/api/storage/migrate-to-r2', source)
        self.assertNotIn('X-Admin-Key', source)

    def test_system_status_uses_canonical_health_for_diagnostics_and_deploy_identity(self):
        source = ROOT.joinpath('static/admin-system.js').read_text(encoding='utf-8')
        self.assertIn("fetch('/health'", source)
        self.assertIn("h.deployment||{}", source)
        self.assertIn("h.configuration?.ok", source)
        self.assertIn("h.migrations?.ok", source)
        self.assertIn("系統診斷", source)
        self.assertNotIn("/api/deployment", source)
        self.assertNotIn("/api/system-diagnostics", source)

    def test_system_module_keeps_existing_security_boundary(self):
        source = ROOT.joinpath('static/admin-system.js').read_text(encoding='utf-8')
        self.assertNotIn('getAdminKey', source)
        self.assertNotIn('professional_title', source)
        self.assertNotIn('responsibility_tags', source)
        self.assertNotIn('localStorage.setItem', source)
        self.assertNotIn('sessionStorage.setItem', source)


if __name__ == '__main__':
    unittest.main()
