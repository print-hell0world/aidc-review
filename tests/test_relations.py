from __future__ import annotations

import unittest

from aidc_review.relations import is_material_text


class RelationTests(unittest.TestCase):
    def test_bridge_text_is_material(self):
        self.assertTrue(is_material_text("UPS电缆桥架 400x100"))
        self.assertTrue(is_material_text("WDZA-YJY"))

    def test_equipment_tag_is_not_material_by_default(self):
        self.assertFalse(is_material_text("MLVR303-3A-TR17"))


if __name__ == "__main__":
    unittest.main()
