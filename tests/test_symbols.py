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


def _synthetic_equipment_page() -> pymupdf.Page:
    import math
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.draw_circle((100, 100), 3.3)                 # transformer: upper circle
    page.draw_circle((100, 105.4), 3.3)               # transformer: lower circle, overlapping
    page.draw_polyline([(98.2, 99.2), (101.8, 99.2), (100, 101.6)])  # delta inside upper circle
    page.draw_line((200, 200), (201.9, 201.9))        # breaker x mark, two separate diagonals
    page.draw_line((200, 201.9), (201.9, 200))
    page.draw_circle((300, 300), 3.3)                 # a lone circle: not a transformer
    ring = lambda cx, cy, r, n=36: [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    page.draw_polyline(ring(400, 100, 15.5))          # generator: outer ring
    page.draw_polyline(ring(400, 100, 12.3))          # generator: inner ring
    page.draw_rect(pymupdf.Rect(500, 100, 520, 140), width=1)  # ups-sized glyph
    page.draw_rect(pymupdf.Rect(503, 104, 517, 118), width=1)
    return page


class NamedGlyphTests(unittest.TestCase):
    def test_transformer_is_a_pair_of_overlapping_bezier_circles(self):
        from aidc_review.symbols import TRANSFORMER_GLYPH, glyph_candidates
        found = glyph_candidates(_synthetic_equipment_page(), TRANSFORMER_GLYPH)
        self.assertEqual(len(found), 1)
        rect = found[0]["rect"]
        self.assertAlmostEqual(rect.x0, 96.7, delta=0.1)
        self.assertAlmostEqual(rect.y0, 96.7, delta=0.1)
        self.assertAlmostEqual(rect.y1, 108.7, delta=0.1)
        self.assertEqual(found[0]["kind"], "transformer")
        self.assertGreaterEqual(found[0]["inner_count"], 1)

    def test_breaker_is_two_crossing_diagonal_segments(self):
        from aidc_review.symbols import BREAKER_GLYPH, glyph_candidates
        found = glyph_candidates(_synthetic_equipment_page(), BREAKER_GLYPH)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["kind"], "breaker")
        self.assertAlmostEqual(found[0]["rect"].x0, 200, delta=0.05)
        self.assertAlmostEqual(found[0]["center"][0], 200.95, delta=0.05)

    def test_generator_is_a_polygon_ring_containing_a_smaller_ring(self):
        from aidc_review.symbols import GENERATOR_GLYPH, glyph_candidates
        found = glyph_candidates(_synthetic_equipment_page(), GENERATOR_GLYPH)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["kind"], "generator")
        self.assertAlmostEqual(found[0]["rect"].width, 31, delta=0.2)
        self.assertEqual(found[0]["inner_count"], 1)

    def test_named_specs_dispatch_and_ups_still_matches(self):
        from aidc_review.symbols import NAMED_GLYPHS, glyph_candidates
        page = _synthetic_equipment_page()
        kinds = sorted(item["kind"] for spec in NAMED_GLYPHS for item in glyph_candidates(page, spec))
        self.assertEqual(kinds, ["breaker", "generator", "transformer", "ups"])

    def test_breaker_in_group_flags_marks_inside_a_group_box(self):
        from aidc_review.symbols import BREAKER_GLYPH, glyph_candidates
        found = glyph_candidates(_synthetic_equipment_page(), BREAKER_GLYPH)
        self.assertFalse(found[0]["in_group"])
        self.assertTrue(glyph_candidates(_synthetic_equipment_page(), BREAKER_GLYPH, group_boxes=[(150, 150, 250, 250)])[0]["in_group"])


class AdjacentLabelTests(unittest.TestCase):
    def test_breaker_and_transformer_pick_the_nearest_matching_text(self):
        from aidc_review.symbols import attach_adjacent_labels
        breaker = {"kind": "breaker", "rect": pymupdf.Rect(100, 100, 102, 102), "center": (101, 101)}
        transformer = {"kind": "transformer", "rect": pymupdf.Rect(100, 110, 107, 122)}
        ocr_items = [
            {"text": "KB1", "score": 0.95, "rect": pymupdf.Rect(104, 99, 112, 102)},
            {"text": "MLVR303-3A-TR17", "score": 0.99, "rect": pymupdf.Rect(110, 110, 140, 113)},
            {"text": "3150kVA", "score": 0.98, "rect": pymupdf.Rect(115, 114, 125, 116)},
            {"text": "UPS/600kVA", "score": 0.99, "rect": pymupdf.Rect(160, 110, 163, 122)},
        ]
        attach_adjacent_labels([breaker, transformer], ocr_items)
        self.assertEqual(breaker["adjacent_texts"], ["KB1"])
        self.assertEqual(transformer["adjacent_texts"], ["MLVR303-3A-TR17", "3150kVA"])
        self.assertNotIn("UPS/600kVA", transformer["adjacent_texts"])

    def test_text_without_equipment_pattern_is_ignored(self):
        from aidc_review.symbols import attach_adjacent_labels
        breaker = {"kind": "breaker", "rect": pymupdf.Rect(100, 100, 102, 102), "center": (101, 101)}
        attach_adjacent_labels([breaker], [{"text": "进线", "score": 0.9, "rect": pymupdf.Rect(103, 99, 110, 102)}])
        self.assertEqual(breaker["adjacent_texts"], [])
        attach_adjacent_labels([breaker], [{"text": "*KB1", "score": 0.9, "rect": pymupdf.Rect(103, 99, 110, 102)}, {"text": "F9F8F6F5F3", "score": 0.7, "rect": pymupdf.Rect(104, 98, 130, 102)}])
        self.assertEqual(breaker["adjacent_texts"], ["*KB1", "F9F8F6F5F3"])


class BandedTemplateTests(unittest.TestCase):
    def test_small_bands_still_find_the_glyph_once(self):
        from unittest.mock import patch
        import cv2
        from pathlib import Path
        import tempfile
        from aidc_review import symbols as module
        doc = pymupdf.open()
        page = doc.new_page(width=300, height=300)
        page.draw_rect(pymupdf.Rect(100, 100, 118.6, 142.4), width=1)
        page.draw_rect(pymupdf.Rect(104, 104, 114.6, 118), width=1)
        page.draw_rect(pymupdf.Rect(200, 220, 218.6, 262.4), width=1)
        with tempfile.TemporaryDirectory() as tmp:
            template = cv2.imread(str(module._save_template(page, pymupdf.Rect(99, 99, 119.6, 143.4), Path(tmp) / "t.png")))
            whole = module.render_template_candidates(page, "ups", template, 150, (0, 0, 625, 625), scales=(1.0,))
            with patch.object(module, "BAND_PX", 60):
                banded = module.render_template_candidates(page, "ups", template, 150, (0, 0, 625, 625), scales=(1.0,))
        self.assertEqual(len(whole), 2)
        self.assertEqual(len(banded), 2)
        for a, b in zip(sorted(whole, key=lambda c: c["bbox"][0]), sorted(banded, key=lambda c: c["bbox"][0])):
            self.assertTrue(module.bbox_iou(a["evidence"]["bbox"], b["evidence"]["bbox"]) > 0.9, (a["bbox"], b["bbox"]))


class GroupOcrTests(unittest.TestCase):
    def test_group_crop_follows_page_rotation_and_keeps_text_coordinates(self):
        import tempfile
        from pathlib import Path
        from aidc_review.symbols import group_ocr_items
        doc = pymupdf.open()
        page = doc.new_page(width=600, height=400)
        page.set_rotation(90)
        seen = {}

        class _Engine:
            def __call__(self, path):
                from PIL import Image
                with Image.open(path) as image:
                    seen["size"] = image.size
                # text box at crop pixels (20, 30)-(120, 50) at 72 dpi
                return [[[[20, 30], [120, 30], [120, 50], [20, 50]], "KB1", 0.9]], 0.1

        with tempfile.TemporaryDirectory() as tmp:
            items = group_ocr_items(page, _Engine(), [(100, 100, 360, 190)], Path(tmp), dpi=72)
        self.assertEqual(seen["size"], (90, 260))  # displayed: the 260x90 unrotated box is 90 wide and 260 tall
        # displayed (x', y') -> unrotated (y', 400 - x'); crop origin displayed (210, 100); text at crop px (20..120, 30..50)
        rect = items[0]["rect"]
        self.assertAlmostEqual(rect.x0, 130, delta=1.5)
        self.assertAlmostEqual(rect.x1, 150, delta=1.5)
        self.assertAlmostEqual(rect.y0, 70, delta=1.5)
        self.assertAlmostEqual(rect.y1, 170, delta=1.5)
