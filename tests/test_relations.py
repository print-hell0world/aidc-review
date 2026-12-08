from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf

from aidc_review.relations import RELATION_PAGES, busbar_observations, is_material_text, material_observations, native_material_observations, observation_kinds
from aidc_review.rendering import pdf_bbox_to_image


def _rotated_page_with_long_line(rotation: int) -> pymupdf.Page:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.draw_line(pymupdf.Point(100, 200), pymupdf.Point(500, 200), width=2)
    page.draw_line(pymupdf.Point(300, 50), pymupdf.Point(300, 90), width=1)  # short, below 50 pt
    page.set_rotation(rotation)
    return page


class _FakeEngine:
    def __init__(self):
        self.calls = []

    def __call__(self, image_path):
        self.calls.append(image_path)
        return [[[[10, 10], [110, 10], [110, 30], [10, 30]], "UPS电缆桥架 400x100", 0.9], [[[10, 50], [110, 50], [110, 70], [10, 70]], "MLVR303-3A-TR17", 0.8]], 0.1


class RelationTests(unittest.TestCase):
    def test_bridge_text_is_material(self):
        self.assertTrue(is_material_text("UPS电缆桥架 400x100"))
        self.assertTrue(is_material_text("WDZA-YJY"))

    def test_equipment_tag_is_not_material_by_default(self):
        self.assertFalse(is_material_text("MLVR303-3A-TR17"))

    def test_material_observations_use_the_given_image_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            image_path = Path(tmp) / "pages" / "p012.png"
            page = _rotated_page_with_long_line(90)
            observations = material_observations(_FakeEngine(), page, image_path=image_path, dpi=72)
            self.assertTrue(image_path.exists())
        self.assertEqual([item["raw_text"] for item in observations], ["UPS电缆桥架 400x100"])
        self.assertTrue(all(item["device_candidate"] is False for item in observations))
        self.assertEqual(observations[0]["reason_code"], "CABLE_TRAY_MATERIAL_ONLY")

    def test_busbar_evidence_lands_on_the_line_when_cropped_back(self):
        # displayed pixel box of the 100..500 x 200 horizontal line, worked out by hand per rotation
        expected = {0: (100, 200, 500, 200), 90: (200, 100, 200, 500), 270: (200, 100, 200, 500)}
        for rotation, box in expected.items():
            page = _rotated_page_with_long_line(rotation)
            observations = busbar_observations(page)
            self.assertEqual(len(observations), 1)
            self.assertEqual(observations[0]["evidence"]["coordinate_source"], "native")
            actual = pdf_bbox_to_image(page, observations[0]["evidence"]["bbox"], 72)
            for got, want in zip(actual, box):
                self.assertAlmostEqual(got, want, delta=1, msg=f"rotation {rotation}: {actual}")

    def test_native_material_text_becomes_an_observation_with_page_coordinates(self):
        doc = pymupdf.open()
        page = doc.new_page(width=600, height=400)
        page.insert_text((100, 200), "GYCT- 400x100 WDZA-YJY", fontsize=10)
        page.insert_text((100, 240), "MLVR303-3A-TR17", fontsize=10)
        observations = native_material_observations(page)
        self.assertEqual([item["raw_text"] for item in observations], ["GYCT- 400x100 WDZA-YJY"])
        self.assertEqual(observations[0]["readable_prefix"], "GYCT-")
        self.assertEqual(observations[0]["evidence"]["coordinate_source"], "native")
        x0, y0, x1, y1 = observations[0]["evidence"]["bbox"]
        self.assertTrue(90 < x0 < 110 and 150 < y0 < 200, observations[0]["evidence"]["bbox"])

    def test_relation_pages_are_configured_by_page_type_not_number(self):
        self.assertEqual([number for number, kind in RELATION_PAGES if kind == "busbar_plan"], [5, 6, 7, 8, 9, 10])
        self.assertEqual([number for number, kind in RELATION_PAGES if kind == "cable_tray_plan"], [12, 13, 14, 15])
        self.assertEqual(observation_kinds("busbar_plan"), ("busbar_relation", "native_material_text", "material_observation"))
        self.assertEqual(observation_kinds("cable_tray_plan"), ("busbar_relation", "native_material_text", "material_observation"))


if __name__ == "__main__":
    unittest.main()
