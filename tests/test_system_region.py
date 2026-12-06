from __future__ import annotations

import unittest

from aidc_review.system_region import SYSTEM_TRUTH, evaluate_system_texts


class SystemRegionTests(unittest.TestCase):
    def test_exact_system_tags(self):
        truth = SYSTEM_TRUTH[17]
        result = evaluate_system_texts(["MLVR303-3A-TR17", "MLVR304-3B-TR18", "3150kVA"], truth)
        self.assertEqual(result["correct_tags"], truth["tags"])
        self.assertEqual(result["missed_tags"], [])
        self.assertTrue(result["capacity_seen"])

    def test_near_or_other_project_tag_is_not_correct(self):
        result = evaluate_system_texts(["MLVR303-3A-TR99", "19G-GB-002"], SYSTEM_TRUTH[17])
        self.assertEqual(result["correct_tags"], [])
        self.assertIn("MLVR303-3A-TR99", result["wrong_or_unverified_tag_candidates"])


if __name__ == "__main__":
    unittest.main()
