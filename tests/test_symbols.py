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


def _synthetic_page(rotation: int = 0) -> pymupdf.Page:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.draw_rect(pymupdf.Rect(100, 100, 300, 260), width=1)        # outer with two inner quads
    page.draw_rect(pymupdf.Rect(110, 110, 140, 150), width=1)
    page.draw_rect(pymupdf.Rect(150, 110, 180, 150), width=1)
    page.draw_rect(pymupdf.Rect(400, 100, 420, 140), width=1)        # ups-sized glyph, one inner quad
    page.draw_rect(pymupdf.Rect(403, 104, 417, 118), width=1)
    page.draw_rect(pymupdf.Rect(500, 300, 560, 360), width=1)        # standalone, no inner shape
    page.draw_line(pymupdf.Point(10, 380), pymupdf.Point(590, 380))
    page.set_rotation(rotation)
    return page


class CompositeGlyphTests(unittest.TestCase):
    def test_composite_glyphs_count_inner_shapes(self):
        from aidc_review.symbols import composite_glyphs
        glyphs = composite_glyphs(_synthetic_page())
        by_width = {round(g["rect"].width): g["inner_count"] for g in glyphs}
        self.assertEqual(by_width, {200: 2, 20: 1})

    def test_glyph_spec_selects_only_matching_shapes(self):
        from aidc_review.symbols import UPS_GLYPH, composite_glyphs, match_spec
        matched = match_spec(composite_glyphs(_synthetic_page()), UPS_GLYPH)
        self.assertEqual([round(item["rect"].x0) for item in matched], [400])
        self.assertEqual(matched[0]["kind"], "ups")

    def test_clusters_group_by_size_and_inner_count(self):
        from aidc_review.symbols import cluster_glyphs
        glyphs = [{"rect": pymupdf.Rect(0, 0, 20, 40), "inner_count": 1}, {"rect": pymupdf.Rect(50, 0, 69, 41), "inner_count": 1},
                  {"rect": pymupdf.Rect(0, 0, 20, 40), "inner_count": 2}, {"rect": pymupdf.Rect(0, 0, 200, 160), "inner_count": 2},
                  {"rect": pymupdf.Rect(0, 0, 203, 163), "inner_count": 2}]
        clusters = cluster_glyphs(glyphs)
        self.assertEqual([(c["size_pt"], c["inner_count"], c["count"]) for c in clusters], [((200, 160), 2, 2), ((20, 40), 1, 2), ((20, 40), 2, 1)])


class RegionPixelTests(unittest.TestCase):
    def test_unrotated_page_region_maps_by_scale(self):
        from aidc_review.symbols import pdf_rect_to_pixel_box
        self.assertEqual(pdf_rect_to_pixel_box(_synthetic_page(), (72, 144, 216, 288), 144), (144, 288, 432, 576))

    def test_rotated_page_region_follows_display_orientation(self):
        from aidc_review.symbols import pdf_rect_to_pixel_box
        page = _synthetic_page(rotation=90)
        box = pdf_rect_to_pixel_box(page, (100, 100, 300, 260), 72)
        self.assertEqual(box, (400 - 260, 100, 400 - 100, 300))
