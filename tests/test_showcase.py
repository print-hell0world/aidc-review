from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pymupdf
from PIL import Image

from aidc_review.showcase import build_showcase, crop_with_box, displayed_box


def _pdf(path: Path, rotation: int = 0) -> Path:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.draw_rect(pymupdf.Rect(100, 100, 140, 160), width=2)
    page.draw_rect(pymupdf.Rect(110, 110, 130, 130), width=1)
    page.insert_text((300, 200), "GYCT-400x100", fontsize=12)
    page.set_rotation(rotation)
    doc.save(path)
    return path


class ShowcaseTests(unittest.TestCase):
    def test_crop_is_jpeg_within_width_and_box_follows_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _pdf(Path(tmp) / "p.pdf", rotation=90)
            with pymupdf.open(path) as doc:
                page = doc[0]
                # unrotated glyph 100..140 x 100..160 -> bottom-left pdf_pt_bl on a 600x400 page
                bbox_bl = [100, 400 - 160, 140, 400 - 100]
                image, box_px, _dpi = crop_with_box(page, bbox_bl, pad_pt=20, max_width=400)
                self.assertLessEqual(image.width, 400)
                self.assertEqual(len(box_px), 4)
                self.assertGreater(box_px[2], box_px[0])
                inner = displayed_box(page, bbox_bl, dpi=72)
                self.assertEqual(inner, (240, 100, 300, 140))
                flat, flat_box, _ = crop_with_box(page, [100, 400 - 200, 300, 400 - 200], pad_pt=20, max_width=400)
                self.assertGreater(flat.width, 0)
                self.assertGreater(flat.height, 0)
                self.assertGreaterEqual(flat_box[3] - flat_box[1], 0)
                full, full_box, _ = crop_with_box(page, [0, 0, 600, 400], pad_pt=0, max_width=400)
                self.assertEqual((full.width, full.height), (400, 600))  # displayed page is 400x600 after 90° rotation
                self.assertEqual(full_box, (0, 0, 400, 600))
                out = Path(tmp) / "showcase"
                items = [{"id": "glyph-1", "page": 1, "label": "UPS 图元候选", "route": "native", "text": "", "bbox_pdf_pt_bl": bbox_bl, "note": "test"}]
                summary = build_showcase(str(path), items, out, extras={"result.json": json.dumps({"ok": True})}, max_width=400)
                self.assertEqual(summary["item_count"], 1)
                with Image.open(out / "glyph-1.jpg") as saved:
                    self.assertEqual(saved.format, "JPEG")
                    self.assertLessEqual(saved.width, 400)
                manifest = json.loads((out / "showcase.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["items"][0]["file"], "glyph-1.jpg")
                self.assertEqual(manifest["items"][0]["page"], 1)
                self.assertTrue((out / "result.json").exists())


if __name__ == "__main__":
    unittest.main()
