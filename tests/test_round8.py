from __future__ import annotations

import unittest

from aidc_review.round8_labels import candidate_texts_from_existing, crop_box_from_relative


class Round8Tests(unittest.TestCase):
    def test_detail_crop_is_fixed_and_bounded(self):
        box = crop_box_from_relative(1000, 800)
        self.assertEqual(box, (150, 296, 385, 433))

    def test_no_existing_candidates_is_explicit(self):
        from pathlib import Path
        self.assertEqual(candidate_texts_from_existing(Path('/tmp/opencode/no-such-round8-input'), 17), [])


if __name__ == "__main__":
    unittest.main()
