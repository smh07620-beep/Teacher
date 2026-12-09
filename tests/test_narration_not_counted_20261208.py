import unittest
from teacher_app.materials import companions


class NarrationCompanionTests(unittest.TestCase):
    def test_bound_narration_is_not_a_learning_item(self):
        items = [
            {"id": "m1", "storageMeta": {}},
            {"id": "n1", "storageMeta": {"mediaKind": "teacher_narration", "sourceMaterialId": "m1"}},
            {"id": "n2", "storageMeta": {"mediaKind": "ai_narration", "sourceMaterialId": "m1"}},
            {"id": "n3", "storageMeta": {"mediaKind": "teacher_narration"}},  # not yet bound
        ]
        self.assertEqual([i["id"] for i in companions.learning_items(items)], ["m1", "n3"])


if __name__ == "__main__":
    unittest.main()
