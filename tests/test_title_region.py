from __future__ import annotations

import unittest

from aidc_review.title_region import TITLE_TRUTH, evaluate_fields, inverse_rotated_point, normalize_text


class TitleRegionTests(unittest.TestCase):
    def test_exact_four_fields(self):
        truth = TITLE_TRUTH[17]
        fields = evaluate_fields(["01-DE-G102", "总体供电系统接线示意图(二)", "01", "施工图"], truth)
        self.assertTrue(all(fields.values()))

    def test_spaces_and_fullwidth_parentheses_are_normalized(self):
        self.assertEqual(normalize_text(" 总体（二） "), "总体(二)")

    def test_partial_title_does_not_pass(self):
        fields = evaluate_fields(["一层平面图"], TITLE_TRUTH[8])
        self.assertFalse(fields["title"])
        self.assertFalse(fields["sheet_no"])

    def test_inverse_rotation_roundtrip(self):
        self.assertEqual(inverse_rotated_point(20, 89, 90, (100, 200)), (10, 20))
        self.assertEqual(inverse_rotated_point(179, 10, 270, (100, 200)), (10, 20))


if __name__ == "__main__":
    unittest.main()
