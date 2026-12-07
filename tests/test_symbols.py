from __future__ import annotations

import unittest

import numpy as np
import pymupdf

from aidc_review.symbols import dedupe_rects, non_max_suppression, pdf_box_to_pixels


class SymbolTests(unittest.TestCase):
    def test_duplicate_paths_are_deduped(self):
        a = pymupdf.Rect(1, 2, 3, 4)
        self.assertEqual(len(dedupe_rects([a, a])), 1)

    def test_pdf_box_to_pixels(self):
        self.assertEqual(pdf_box_to_pixels((72, 144, 216, 288), 144), (144, 288, 432, 576))

    def test_nms_keeps_best_distinct_candidate(self):
        candidates = [
            {"bbox": [0, 0, 10, 10], "score": 0.9},
            {"bbox": [0, 0, 10, 10], "score": 0.8},
            {"bbox": [20, 20, 30, 30], "score": 0.7},
        ]
        self.assertEqual(len(non_max_suppression(candidates)), 2)


if __name__ == "__main__":
    unittest.main()
