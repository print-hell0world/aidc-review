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


class TemplatePeakTests(unittest.TestCase):
    def test_local_maxima_only_and_cap(self):
        from aidc_review.symbols import template_peaks
        matched = np.zeros((12, 12), dtype=np.float32)
        matched[2, 2] = 0.9
        matched[2, 3] = 0.85
        matched[7, 7] = 0.8
        matched[5, 5] = 0.3
        peaks = template_peaks(matched, threshold=0.7, cap=10, radius=2)
        self.assertEqual(sorted(round(p["score"], 2) for p in peaks), [0.8, 0.9])
        self.assertEqual(len(template_peaks(matched, threshold=0.7, cap=1, radius=2)), 1)
        self.assertAlmostEqual(template_peaks(matched, threshold=0.7, cap=1, radius=2)[0]["score"], 0.9, places=5)
