from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen
from http.server import HTTPServer

import pymupdf
from PIL import Image, ImageChops

from aidc_review.config import ROUTE_IDS
from aidc_review.io import sha256_file, write_json
from aidc_review.locate import LocateError, Locator, PageImageUnavailable, PageLocked, dpi_of_page_image, record_evidence_ids
from aidc_review.manifest import page_geometry
from aidc_review.rendering import image_evidence, native_evidence, page_pixel_size, pdf_bbox_to_image, pdf_bbox_to_pixels, displayed_point
from aidc_review.server import handler_for

DPI = 96
MARK = pymupdf.Rect(150, 100, 250, 160)  # drawn on the unrotated page in absolute PDF points


def make_pdf(path: Path, crop_offset: bool = True) -> None:
    with pymupdf.open() as document:
        for number in range(1, 18):
            page = document.new_page(width=600, height=400)
            if number in (5, 17):
                page.draw_rect(MARK, color=None, fill=(1, 0, 0))
            if number == 5:
                if crop_offset:
                    page.set_cropbox(pymupdf.Rect(100, 100, 500, 300))
                page.set_rotation(90)
        document.save(path)


def red_pixel_box(page: pymupdf.Page, dpi: int) -> list[int]:
    """Where the red mark actually lands in pymupdf's rendering at this dpi: the ground truth for every pt → px test."""
    pixmap = page.get_pixmap(dpi=dpi, alpha=False)
    red, green, blue = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples).split()
    mask = red.point(lambda value: 255 if value > 200 else 0)
    for channel in (green, blue):
        mask = ImageChops.multiply(mask, channel.point(lambda value: 255 if value < 100 else 0))
    return list(mask.getbbox())


class PixelTransformTests(unittest.TestCase):
    def test_boxes_follow_rotation_and_cropbox_like_the_rendered_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rotations.pdf"
            make_pdf(path)
            with pymupdf.open(path) as document:
                for number, rotation in ((5, 90), (17, 0)):
                    page = document[number - 1]
                    self.assertEqual(page.rotation, rotation)
                    crop = page.cropbox
                    mark_relative = [MARK.x0 - crop.x0, MARK.y0 - crop.y0, MARK.x1 - crop.x0, MARK.y1 - crop.y0]
                    for dpi in (72, DPI, 150):
                        evidence = native_evidence(page, mark_relative)  # what the native route stores
                        self.assertEqual(evidence["space"], "pdf_pt_bl")
                        pixels = pdf_bbox_to_pixels(evidence["bbox"], list(crop), rotation, dpi)
                        for got, want in zip(pixels, red_pixel_box(page, dpi)):
                            self.assertAlmostEqual(got, want, delta=1.0, msg=f"page {number} at {dpi} dpi: {pixels}")

    def test_pixel_box_is_the_exact_inverse_of_image_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rotations.pdf"
            make_pdf(path)
            with pymupdf.open(path) as document:
                for number in (5, 17):
                    page = document[number - 1]
                    for dpi in (72, DPI, 150):
                        seen = red_pixel_box(page, dpi)  # what an OCR route would report
                        evidence = image_evidence(page, seen, dpi)
                        back = pdf_bbox_to_pixels(evidence["bbox"], list(page.cropbox), page.rotation, dpi)
                        for got, want in zip(back, seen):
                            self.assertAlmostEqual(got, want, delta=0.01, msg=f"page {number} at {dpi} dpi")

    def test_pure_transform_matches_the_pymupdf_page_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rotations.pdf"
            make_pdf(path)
            with pymupdf.open(path) as document:
                page = document[4]
                crop, rotation = list(page.cropbox), page.rotation
                self.assertEqual(crop, [100.0, 100.0, 500.0, 300.0])
                for bbox in ([0, 0, 10, 10], [50, 240, 50, 300], [-20, 33.3, 400, 190.5]):
                    for dpi in (72, 96, 150):
                        pure = pdf_bbox_to_pixels(bbox, crop, rotation, dpi)
                        for got, want in zip(pure, pdf_bbox_to_image(page, bbox, dpi)):
                            self.assertAlmostEqual(got, want, delta=0.001)
                for rotation_value in (0, 90, 180, 270):
                    page.set_rotation(rotation_value)
                    for x, y in ((0, 0), (120, 33), (400, 200)):
                        got = displayed_point(x, y, rotation_value, 400, 200)
                        want = pymupdf.Point(x, y) * page.rotation_matrix
                        for value, expected in zip(got, want):
                            self.assertAlmostEqual(value, expected, delta=1e-6, msg=f"rotation {rotation_value}")
        with self.assertRaises(ValueError):
            displayed_point(1, 1, 45, 400, 200)

    def test_page_pixel_size_is_what_pymupdf_renders(self):
        self.assertEqual(page_pixel_size([0, 0, 3382, 2395], 0, 150), (7046, 4990))
        self.assertEqual(page_pixel_size([0, 0, 4224, 2395], 90, 150), (4990, 8800))
        self.assertEqual(page_pixel_size([100, 100, 500, 300], 270, 72), (200, 400))
        self.assertEqual(page_pixel_size([0, 0, 100, 50], 0, 150), (209, 105))

    def test_dpi_is_read_off_a_full_page_render_only(self):
        self.assertEqual(dpi_of_page_image([0, 0, 600, 400], 0, 800, 534), 96.0)  # 534 = ceil(400 * 96 / 72)
        self.assertEqual(dpi_of_page_image([100, 100, 500, 300], 90, 200, 400), 72.0)
        self.assertEqual(dpi_of_page_image([0, 0, 600, 400], 0, 400, 267), 48.0)
        self.assertIsNone(dpi_of_page_image([0, 0, 600, 400], 0, 300, 300))  # not a full-page render: nothing can be placed on it


class WorkbenchLocateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.pdf = self.root / "source.pdf"
        make_pdf(self.pdf)
        with pymupdf.open(self.pdf) as document:
            geometry = {number: page_geometry(document[number - 1], DPI) for number in (2, 5, 17)}
            self.truth5, self.truth17 = red_pixel_box(document[4], DPI), red_pixel_box(document[16], DPI)
            crop5 = document[4].cropbox
            mark5 = native_evidence(document[4], [MARK.x0 - crop5.x0, MARK.y0 - crop5.y0, MARK.x1 - crop5.x0, MARK.y1 - crop5.y0])
            mark17 = native_evidence(document[16], list(MARK))
            whole17 = {"space": "pdf_pt_bl", "bbox": [0, 0, 600, 400], "coordinate_source": "native", "origin_box": "cropbox"}
        page_records = {number: {"page_id": f"strong-current:p{number:03d}", "physical_page": number, "role": "development", "geometry": geometry[number]} for number in (2, 5, 17)}
        self.evidence = [
            {"evidence_id": "ev-mark5", "observation_id": "obs-mark5", "page_id": "strong-current:p005", "route_id": "native", **mark5},
            {"evidence_id": "ev-mark17", "observation_id": "obs-mark17", "page_id": "strong-current:p017", "route_id": "local_ocr", **mark17},
            {"evidence_id": "ev-page17", "observation_id": "obs-page17", "page_id": "strong-current:p017", "route_id": "native", **whole17},
            {"evidence_id": "ev-nobox", "observation_id": "obs-nobox", "page_id": "strong-current:p017", "route_id": "multimodal", "space": "pdf_pt_bl", "bbox": None},
        ]
        self.result = {
            "run": {"run_id": "locate-test", "round_id": 1, "mode": "development"},
            "pages": list(page_records.values()),
            "evidence": self.evidence,
            "source_observations": [
                {"observation_id": "obs-mark5", "kind": "pdf_text", "raw": {"text": "MLVR303-3A-TR17"}, "evidence": mark5},
                {"observation_id": "obs-mark17", "kind": "ocr_text", "raw": {"text": "3150kVA"}, "evidence": mark17},
                {"observation_id": "obs-page17", "kind": "native_page_summary", "raw": {"text": "{}"}, "evidence": whole17},
            ],
            "derived_entities": [
                {"entity_id": "ent-5", "evidence_ids": ["ev-mark5"], "physical_pages": [5]},
                {"entity_id": "ent-17", "evidence_ids": ["ev-mark17", "ev-page17", "ev-nobox"], "physical_pages": [17]},
                {"entity_id": "ent-nobox", "evidence_ids": ["ev-nobox"], "physical_pages": [17]},
            ],
            "equipment_items": [
                {"item_id": "item-direct", "entity_ids": [], "evidence_ids": ["ev-mark17"], "name_raw": "UPS", "status": "pending"},
                {"item_id": "item-via-entity", "entity_ids": ["ent-5"], "name_raw": "transformer", "status": "pending"},
                {"item_id": "item-unlocated", "entity_ids": ["ent-nobox"], "name_raw": "GLM candidate", "status": "pending"},
            ],
            "review_issues": [
                {"issue_id": "issue-two-pages", "entity_ids": ["ent-5", "ent-17"], "evidence": [{"entity_id": "ent-5", "physical_page": 5, "evidence_ids": ["ev-mark5"]}], "title": "容量不一致", "status": "needs_human_confirmation"},
            ],
            "rule_evaluations": [], "title_fields": [], "human_review": [],
            "coverage": {"not_checked": [], "unable_to_judge": [], "blind_spots": []},
            "routes": {route: {"route_id": route, "status": "completed"} for route in ROUTE_IDS},
        }
        self.manifest = {"run_id": "locate-test", "round_id": 1, "mode": "development", "render_dpi": DPI, "source": {"source_path": str(self.pdf), "source_ref": self.pdf.name}, "pages": list(page_records.values())}
        self.run_dir = self.write_run("run")

    def tearDown(self):
        self.tmp.cleanup()

    def write_run(self, name: str, manifest: dict | None = None) -> Path:
        run_dir = self.root / name
        (run_dir / "exports").mkdir(parents=True)
        write_json(run_dir / "input-manifest.json", manifest or self.manifest)
        digest = write_json(run_dir / "result.json", self.result)
        (run_dir / "result.sha256").write_text(f"{digest}  result.json\n", encoding="utf-8")
        return run_dir

    def serve(self, run_dir: Path):
        handler = handler_for(run_dir)
        handler.log_message = lambda *args: None
        server = HTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def get(path: str):
            try:
                response = urlopen(f"http://127.0.0.1:{server.server_address[1]}{path}")
            except HTTPError as error:
                response = error
            return response.status, response.headers, response.read()

        return get, lambda: (server.shutdown(), server.server_close())

    def test_record_evidence_follows_entities_and_issue_references(self):
        entities = {item["entity_id"]: item for item in self.result["derived_entities"]}
        self.assertEqual(record_evidence_ids({"evidence_ids": ["ev-mark17"], "entity_ids": []}, entities), ["ev-mark17"])
        self.assertEqual(record_evidence_ids({"entity_ids": ["ent-5"]}, entities), ["ev-mark5"])
        self.assertEqual(record_evidence_ids({"entity_ids": ["ent-5", "ent-17"], "evidence": [{"evidence_ids": ["ev-mark5"]}]}, entities), ["ev-mark5", "ev-mark17", "ev-page17", "ev-nobox"])
        # odd shapes in one record never stop the index: only id strings count
        self.assertEqual(record_evidence_ids({"evidence_ids": ["ev-mark17", {"evidence_id": "ev-page17"}, 3], "entity_ids": "ent-5", "evidence": {"evidence_ids": ["ev-mark5"]}}, entities), ["ev-mark17"])
        self.assertEqual(record_evidence_ids({"entity_ids": ["ent-5"], "evidence": [{"entity_id": "ent-17", "evidence_ids": "ev-mark17"}, "x"]}, entities), ["ev-mark5"])

    def test_locate_flags_the_record_boxes_and_lands_them_on_the_rendered_page(self):
        locator = Locator(self.run_dir)
        first = locator.locate("item-direct")
        self.assertEqual((first["page"], first["target_pages"]), (17, [17]))
        self.assertEqual(first["image"]["source"], "rendered")
        self.assertTrue((self.run_dir / "pages" / "p017.png").exists())
        by_id = {box["evidence_id"]: box for box in first["boxes"]}
        self.assertEqual(set(by_id), {"ev-mark17", "ev-page17"})  # only evidence that belongs to a candidate entry
        self.assertEqual(by_id["ev-mark17"]["owners"], ["item-direct", "issue-two-pages"])
        self.assertEqual((by_id["ev-mark17"]["selected"], by_id["ev-page17"]["selected"]), (True, False))
        self.assertEqual(by_id["ev-mark17"]["text"], "3150kVA")
        self.assertEqual(by_id["ev-mark17"]["kind"], "ocr_text")
        for got, want in zip(by_id["ev-mark17"]["px"], self.truth17):
            self.assertAlmostEqual(got, want, delta=1.0)
        self.assertEqual(first["focus"], by_id["ev-mark17"]["px"])
        self.assertEqual(locator.page_image(17)["source"], "file")  # rendered once, then reused

    def test_rotated_page_with_offset_cropbox_is_located_through_the_entity(self):
        locator = Locator(self.run_dir)
        found = locator.locate("item-via-entity")
        self.assertEqual((found["page"], found["target_pages"]), (5, [5]))
        box = found["boxes"][0]
        self.assertEqual((box["owners"], box["selected"]), (["item-via-entity", "issue-two-pages"], True))
        for got, want in zip(box["px"], self.truth5):
            self.assertAlmostEqual(got, want, delta=1.0, msg=f"rotated 90° with cropbox offset: {box['px']} vs {self.truth5}")
        self.assertEqual((found["image"]["width"], found["image"]["height"]), page_pixel_size([100, 100, 500, 300], 90, DPI))

    def test_issue_spans_two_pages_and_each_page_can_be_shown(self):
        locator = Locator(self.run_dir)
        first = locator.locate("issue-two-pages")
        self.assertEqual((first["page"], first["target_pages"]), (5, [5, 17]))
        self.assertEqual([box["evidence_id"] for box in first["boxes"] if box["selected"]], ["ev-mark5"])
        second = locator.locate("issue-two-pages", page=17)
        self.assertEqual(sorted(box["evidence_id"] for box in second["boxes"] if box["selected"]), ["ev-mark17", "ev-page17"])
        x0, y0, x1, y1 = second["focus"]
        self.assertEqual((round(x0), round(y0), round(x1), round(y1)), (0, 0, 600 * DPI // 72, 400 * DPI // 72))

    def test_entry_without_located_evidence_has_no_page_and_draws_nothing(self):
        found = Locator(self.run_dir).locate("item-unlocated")
        self.assertEqual((found["page"], found["target_pages"], found["boxes"], found["focus"]), (None, [], [], None))
        self.assertEqual((found["image"]["available"], found["image"]["error"]), (False, "no evidence with coordinates"))
        self.assertFalse((self.run_dir / "pages").exists())  # nothing was rendered for it
        self.assertEqual(Locator(self.run_dir).locate("item-unlocated", page=17)["page"], 17)  # unless a page is asked for
        self.assertEqual([box["selected"] for box in Locator(self.run_dir).locate("item-unlocated", page=17)["boxes"]], [False, False])

    def test_locked_and_unknown_pages_and_targets_are_refused(self):
        locator = Locator(self.run_dir)
        with self.assertRaises(PageLocked):
            locator.locate(page=2)
        with self.assertRaises(PageLocked):
            locator.page_image(2)
        with self.assertRaises(LocateError):
            locator.locate(page=6)
        with self.assertRaises(LocateError):
            locator.locate("item-missing")

    def test_missing_page_image_without_source_pdf_still_gives_the_boxes(self):
        manifest = {**self.manifest, "source": {"source_path": str(self.root / "moved-away.pdf"), "source_ref": "x.pdf"}}
        run_dir = self.write_run("no-source", manifest)
        found = Locator(run_dir).locate("item-direct")
        self.assertFalse(found["image"]["available"])
        self.assertIn("moved-away.pdf", found["image"]["error"])
        self.assertEqual((found["image"]["width"], found["image"]["height"]), (800, 534))
        self.assertEqual([box["evidence_id"] for box in found["boxes"] if box["selected"]], ["ev-mark17"])

    def test_page_image_is_taken_from_another_round_of_the_same_frozen_source(self):
        digest = sha256_file(self.pdf)
        frozen = {**self.manifest, "source": {**self.manifest["source"], "sha256": digest}}
        first = self.write_run("family/round-1", frozen)
        self.assertEqual(Locator(first).page_image(17)["source"], "rendered")  # round 1 rendered the page once
        stranger = self.write_run("family/round-0", {**frozen, "source": {**frozen["source"], "sha256": "0" * 64}})  # another source: checked first by name, never taken
        (stranger / "pages").mkdir()
        with pymupdf.open(self.pdf) as document:
            document[16].get_pixmap(dpi=72, alpha=False).save(stranger / "pages" / "p017.png")
        write_json(stranger / "pages" / "p017-image.json", {"width": 800, "height": 534, "dpi": DPI})  # a sidecar that claims the right size
        later = self.write_run("family/round-2", {**frozen, "source": {**frozen["source"], "source_path": str(self.root / "gone" / self.pdf.name)}})
        image = Locator(later).page_image(17)
        self.assertEqual((image["source"], image["width"], image["height"]), ("reused", 800, 534))
        self.assertEqual(sha256_file(later / "pages" / "p017.png"), sha256_file(first / "pages" / "p017.png"))
        with Image.open(later / "pages" / "p017.png") as copied:
            self.assertEqual(copied.size, (800, 534))
        self.assertEqual(Locator(later).page_image(17)["source"], "file")  # kept as this run's own page image
        self.assertFalse((first / "pages" / "p005.png").exists())  # no round ever rendered page 5: a run that can, renders it itself
        self.assertEqual(Locator(self.write_run("family/round-3", frozen)).page_image(5)["source"], "rendered")

    def test_frozen_source_is_found_by_digest_when_the_recorded_path_is_gone(self):
        digest = sha256_file(self.pdf)
        (self.root / "source").mkdir()
        shutil.copyfile(self.pdf, self.root / "source" / self.pdf.name)
        moved = {**self.manifest, "source": {"source_path": str(self.root / "old-machine" / self.pdf.name), "source_ref": self.pdf.name, "sha256": digest}}
        run_dir = self.write_run("moved", moved)
        self.assertEqual(Locator(run_dir).page_image(17)["source"], "rendered")
        self.assertTrue((run_dir / "pages" / "p017.png").exists())
        (self.root / "source" / self.pdf.name).write_bytes(b"not the frozen pdf")  # the same name is not enough
        with self.assertRaises(PageImageUnavailable) as refused:
            Locator(self.write_run("moved-2", moved)).page_image(17)
        self.assertIn("old-machine", str(refused.exception))

    def test_boxes_follow_the_dpi_the_page_image_was_really_rendered_at(self):
        run_dir = self.write_run("sidecar")
        png, meta = run_dir / "pages" / "p017.png", run_dir / "pages" / "p017-image.json"
        Locator(run_dir).page_image(17)
        os.remove(meta)  # sidecar lost: the dpi is read off the pixel size
        self.assertEqual(Locator(run_dir).page_image(17)["dpi"], DPI)
        with Image.open(png) as image:  # someone replaced the file with a half-size copy: still aligned, at its true dpi
            image.resize((400, 267), Image.LANCZOS).save(png)
        found = Locator(run_dir).locate("item-direct")
        self.assertEqual(found["image"]["dpi"], 48.0)
        for got, want in zip(found["focus"], self.truth17):
            self.assertAlmostEqual(got, want / 2, delta=1.0)
        with Image.open(png) as image:  # a crop or a thumbnail of another shape is refused, never drawn on misaligned
            image.crop((0, 0, 300, 300)).save(png)
        found = Locator(run_dir).locate("item-direct")
        self.assertEqual((found["image"]["available"], found["image"]["dpi"]), (False, DPI))
        self.assertIn("not a full-page render", found["image"]["error"])
        self.assertEqual([box["evidence_id"] for box in found["boxes"] if box["selected"]], ["ev-mark17"])  # the boxes are still reported
        png.write_bytes(b"truncated")  # an unreadable page image is reported, not a server error
        found = Locator(run_dir).locate("item-direct")
        self.assertEqual((found["image"]["available"], found["page"]), (False, 17))
        self.assertIn("cannot be read as an image", found["image"]["error"])

    def test_workbench_endpoints_over_http(self):
        (self.run_dir / "pages").mkdir()
        (self.run_dir / "pages" / "p002.png").write_bytes(b"not a page")  # a stray image of a locked page is never served
        (self.run_dir / "pages" / "p005.png").write_bytes(b"existing page image")
        write_json(self.run_dir / "pages" / "p005-image.json", {"width": 200, "height": 400, "dpi": 72})
        get, stop = self.serve(self.run_dir)
        try:
            status, headers, body = get("/api/locate?target_id=item-via-entity")
            self.assertEqual(status, 200)
            found = json.loads(body)
            self.assertEqual(found["image"], {"url": "/api/pages/5.png", "width": 200, "height": 400, "dpi": 72, "available": True, "source": "file"})
            self.assertEqual(found["boxes"][0]["px"], [140.0, 50.0, 200.0, 150.0])  # the mark at 72 dpi, worked out per rotation 90 with cropbox offset
            status, headers, body = get("/api/pages/5.png")
            self.assertEqual((status, body, headers["Content-Type"]), (200, b"existing page image", "image/png"))
            status, headers, body = get("/api/pages/17.png")  # rendered on demand and cached as pages/p017.png
            self.assertEqual(status, 200)
            self.assertEqual(body, (self.run_dir / "pages" / "p017.png").read_bytes())
            self.assertEqual(json.loads(get("/api/locate?target_id=item-direct")[2])["image"]["source"], "file")
            self.assertEqual(get("/api/pages/2.png")[0], 403)
            self.assertEqual(json.loads(get("/api/locate?page=2")[2])["error"], "physical page 2 is locked: not read, not rendered")
            self.assertEqual(get("/api/pages/6.png")[0], 404)
            self.assertEqual(get("/api/locate?target_id=item-missing")[0], 404)
            self.assertEqual(get("/api/locate?page=seventeen")[0], 400)
            status, _, body = get("/")
            self.assertIn(b"/api/locate?target_id=", body)
            run = json.loads(get("/api/run")[2])
            self.assertEqual([gate["gate_id"] for gate in run["human_gates"]], ["G1", "G2", "G3", "G4"])
            exported = json.loads(get("/api/export")[2])
            self.assertNotIn("human_gates", exported)  # the cached result is not mutated by /api/run
            self.result["equipment_items"][0]["status"] = "accepted"  # a human action rewrites result.json: the cache must follow
            write_json(self.run_dir / "result.json", self.result)
            self.assertEqual(json.loads(get("/api/run")[2])["equipment_items"][0]["status"], "accepted")
        finally:
            stop()


if __name__ == "__main__":
    unittest.main()
