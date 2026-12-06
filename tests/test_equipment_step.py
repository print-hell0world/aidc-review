from __future__ import annotations

import unittest

from aidc_review.equipment_step import make_observation, validate_equipment_scope
from aidc_review.system_region import SYSTEM_TRUTH


class EquipmentStepTests(unittest.TestCase):
    def test_exact_four_pending_candidates(self):
        items = [{"tag": tag, "status": "pending", "human_review": {"state": "pending"}} for truth in SYSTEM_TRUTH.values() for tag in truth["tags"]]
        self.assertIsNone(validate_equipment_scope(items))

    def test_extra_or_auto_accepted_candidate_is_rejected(self):
        items = [{"tag": tag, "status": "pending", "human_review": {"state": "pending"}} for truth in SYSTEM_TRUTH.values() for tag in truth["tags"]]
        items[0]["status"] = "accepted"
        with self.assertRaises(ValueError):
            validate_equipment_scope(items)

    def test_missing_glm_bbox_is_not_evidence(self):
        item = make_observation("obs-test", "multimodal", "p", 17, "equipment_tag", "X", {"space": "pdf_pt_bl", "bbox": None}, "glm")
        self.assertEqual(item["evidence_ids"], [])


if __name__ == "__main__":
    unittest.main()
