from __future__ import annotations

import argparse
import math
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image

from .io import write_json
from .rendering import image_evidence
from .round8_labels import DETAIL_RELATIVE_FULL, crop_box_from_relative

EXPECTED_UPS_PER_DETAIL = 10


def rect_key(rect: pymupdf.Rect) -> tuple:
    return tuple(round(value, 2) for value in (rect.x0, rect.y0, rect.x1, rect.y1))


def dedupe_rects(rects: list[pymupdf.Rect]) -> list[pymupdf.Rect]:
    unique = {}
    for rect in rects:
        unique.setdefault(rect_key(rect), rect)
    return list(unique.values())


def vector_ups_candidates(page: pymupdf.Page) -> list[dict]:
    drawings = page.get_drawings()
    candidates = []
    for outer in drawings:
        rect = outer["rect"]
        if outer["type"] != "s" or not outer["items"] or outer["items"][0][0] != "qu":
            continue
        if not (16 <= rect.width <= 21 and 38 <= rect.height <= 47 and 0.36 <= rect.width / rect.height <= 0.53):
            continue
        inner_quads = []
        for inner in drawings:
            box = inner["rect"]
            if inner["type"] != "s" or not inner["items"] or inner["items"][0][0] != "qu":
                continue
            if box.width > rect.width * 0.75 or box.height > rect.height * 0.45:
                continue
            if box.x0 >= rect.x0 and box.x1 <= rect.x1 and box.y0 >= rect.y0 and box.y1 <= rect.y0 + rect.height * 0.72:
                inner_quads.append(inner)
        if inner_quads:
            candidates.append({"rect": rect, "inner_quads": inner_quads, "shape_score": 1.0})
    deduped = dedupe_rects([item["rect"] for item in candidates])
    result = []
    for rect in deduped:
        evidence = image_evidence(page, [rect.x0, rect.y0, rect.x1, rect.y1], 72)
        result.append({"kind": "ups", "bbox": [rect.x0, rect.y0, rect.x1, rect.y1], "evidence": evidence})
    return result


def template_from_page(page: pymupdf.Page, output: Path) -> Path:
    drawings = page.get_drawings()
    reference = None
    for drawing in drawings:
        rect = drawing["rect"]
        if abs(rect.x0 - 755.4) < 0.2 and abs(rect.y0 - 1179.28) < 0.2:
            reference = rect
            break
    if reference is None:
        raise ValueError("development UPS reference rectangle not found")
    clip = pymupdf.Rect(reference.x0 - 1, reference.y0 - 1, reference.x1 + 1, reference.y1 + 1)
    pixmap = page.get_pixmap(dpi=150, clip=clip, alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    return output


def non_max_suppression(candidates: list[dict], iou_threshold=0.2) -> list[dict]:
    def iou(a, b):
        x0, y0 = max(a["bbox"][0], b["bbox"][0]), max(a["bbox"][1], b["bbox"][1])
        x1, y1 = min(a["bbox"][2], b["bbox"][2]), min(a["bbox"][3], b["bbox"][3])
        inter = max(0, x1 - x0) * max(0, y1 - y0)
        area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
        return inter / (area(a["bbox"]) + area(b["bbox"]) - inter) if inter else 0
    result = []
    kept_cells: dict[tuple[int, int], list[dict]] = {}
    cell = max([max(c["bbox"][2] - c["bbox"][0], c["bbox"][3] - c["bbox"][1]) for c in candidates] or [1])
    for candidate in sorted(candidates, key=lambda item: item["score"], reverse=True):
        cx, cy = int(candidate["bbox"][0] // cell), int(candidate["bbox"][1] // cell)
        neighbours = [kept for dx in (-1, 0, 1) for dy in (-1, 0, 1) for kept in kept_cells.get((cx + dx, cy + dy), [])]
        if all(iou(candidate, existing) < iou_threshold for existing in neighbours):
            result.append(candidate)
            kept_cells.setdefault((cx, cy), []).append(candidate)
    return result


TEMPLATE_SCALES = (0.35, 0.5, 0.65, 0.85, 0.95, 1.0, 1.05, 1.15)
TEMPLATE_THRESHOLD = 0.74
TEMPLATE_PEAK_CAP = 5000


def template_peaks(matched: np.ndarray, threshold: float, cap: int, radius: int) -> list[dict]:
    """Keep only local maxima above the threshold, best first, never more than cap."""
    kernel = np.ones((2 * radius + 1, 2 * radius + 1), dtype=np.uint8)
    peaks = matched >= cv2.dilate(matched, kernel)
    ys, xs = np.where(peaks & (matched >= threshold))
    order = np.argsort(-matched[ys, xs], kind="stable")[:cap]
    return [{"x": int(xs[i]), "y": int(ys[i]), "score": float(matched[ys[i], xs[i]])} for i in order]


def render_ups_candidates(page: pymupdf.Page, template: np.ndarray, dpi: int, detail_box: tuple[int, int, int, int]) -> list[dict]:
    pixmap = page.get_pixmap(dpi=dpi, alpha=False)
    full = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3)
    region = full[detail_box[1]:detail_box[3], detail_box[0]:detail_box[2]]
    gray = cv2.cvtColor(region, cv2.COLOR_RGB2GRAY)
    template_gray = cv2.cvtColor(template, cv2.COLOR_RGB2GRAY)
    candidates = []
    for scale in TEMPLATE_SCALES:
        scaled = cv2.resize(template_gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        h, w = scaled.shape[:2]
        if h >= gray.shape[0] or w >= gray.shape[1]:
            continue
        matched = cv2.matchTemplate(gray, scaled, cv2.TM_CCOEFF_NORMED)
        radius = max(1, min(h, w) // 4)
        for peak in template_peaks(matched, TEMPLATE_THRESHOLD, TEMPLATE_PEAK_CAP, radius):
            x, y = peak["x"], peak["y"]
            bbox = [detail_box[0] + x, detail_box[1] + y, detail_box[0] + x + w, detail_box[1] + y + h]
            candidates.append({"kind": "ups", "bbox": bbox, "score": peak["score"], "scale": scale, "evidence": image_evidence(page, bbox, dpi)})
    return non_max_suppression(candidates)


def run_symbol_experiment(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    with pymupdf.open(source) as document:
        template_path = template_from_page(document[16], output / "ups-template.png")
        template = cv2.imread(str(template_path))
        pages = {}
        for number in range(17, 23):
            page = document[number - 1]
            with pymupdf.open(source) as _:
                pass
            pix = page.get_pixmap(dpi=150, alpha=False)
            full = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            detail_box = crop_box_from_relative(full.width, full.height)
            vector = [item for item in vector_ups_candidates(page) if _inside_detail(item["bbox"], detail_box)]
            render = render_ups_candidates(page, template, 150, detail_box)
            pages[number] = {"vector_count": len(vector), "render_count": len(render), "vector": vector, "render": render}
            write_json(output / f"p{number:03d}-symbols.json", pages[number])
    write_json(output / "symbol-results.json", pages)
    return pages


def _inside_detail(bbox: list[float], detail_box: tuple[int, int, int, int]) -> bool:
    center_x = (bbox[0] + bbox[2]) / 2
    center_y = (bbox[1] + bbox[3]) / 2
    return detail_box[0] <= center_x <= detail_box[2] and detail_box[1] <= center_y <= detail_box[3]


def run_symbol_fallback(args: argparse.Namespace) -> dict:
    from .system_region import glm_system

    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    with pymupdf.open(source) as document:
        for number in args.pages:
            if number not in range(17, 23):
                raise ValueError("fallback is limited to development pages 17–22")
            page = document[number - 1]
            pixmap = page.get_pixmap(dpi=150, alpha=False)
            full = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            detail_box = crop_box_from_relative(full.width, full.height)
            detail = full.crop(detail_box)
            image_path = output / f"p{number:03d}-fallback-detail.png"
            detail.save(image_path)
            result = glm_system(image_path, page, detail_box, 150)
            result["ups_label_candidates"] = [item["raw_text"] for item in result.get("observations", []) if "UPS" in item["raw_text"].upper()]
            write_json(output / f"p{number:03d}-fallback-glm.json", result)
            results[number] = result
    write_json(output / "fallback-results.json", results)
    return results


def locate_equipment_region(page: pymupdf.Page) -> dict:
    """Select a content-rich half without depending on a fixed page-side template."""
    candidates = []
    width, height = page.cropbox.width, page.cropbox.height
    drawings = page.get_cdrawings()
    for name, box in (
        ("left_half", (0, 0, width / 2, height)),
        ("right_half", (width / 2, 0, width, height)),
        ("left_two_thirds", (0, 0, width * 2 / 3, height)),
        ("right_two_thirds", (width / 3, 0, width, height)),
    ):
        score = 0
        for drawing in drawings:
            rect = pymupdf.Rect(drawing["rect"])
            center_x = (rect.x0 + rect.x1) / 2
            center_y = (rect.y0 + rect.y1) / 2
            if box[0] <= center_x <= box[2] and box[1] <= center_y <= box[3]:
                score += 1
        candidates.append({"name": name, "box": tuple(int(value) for value in box), "score": score})
    best = max(candidates, key=lambda item: item["score"])
    return best


def pdf_box_to_pixels(box: tuple[int, int, int, int], dpi: int) -> tuple[int, int, int, int]:
    return tuple(int(round(value * dpi / 72.0)) for value in box)


def run_auto_symbol_page(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    number = args.page
    if number != 19:
        raise ValueError("automatic region recovery is currently scoped to page 19")
    with pymupdf.open(source) as document:
        page = document[number - 1]
        location = locate_equipment_region(page)
        template_path = template_from_page(document[16], output / "ups-template.png")
        template = cv2.imread(str(template_path))
        dpi = 150
        pixel_box = pdf_box_to_pixels(location["box"], dpi)
        vector = [item for item in vector_ups_candidates(page) if _inside_detail(item["bbox"], location["box"])]
        render = render_ups_candidates(page, template, dpi, pixel_box)
        write_json(output / "auto-region-result.json", {"page": number, "location": {**location, "pixel_box": pixel_box}, "vector_count": len(vector), "render_count": len(render), "vector": vector, "render": render})
        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        image.crop(pixel_box).save(output / "auto-region.png")
        if args.fallback:
            from .system_region import glm_system
            fallback = glm_system(output / "auto-region.png", page, pixel_box, dpi)
            write_json(output / "auto-region-fallback.json", fallback)
            return {"location": location, "vector_count": len(vector), "render_count": len(render), "fallback": fallback}
    return {"location": location, "vector_count": len(vector), "render_count": len(render)}


def add_symbol_fallback_parser(subparsers) -> None:
    parser = subparsers.add_parser("symbols-fallback", help="call GLM only on failed vector-UPS detail crops")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--pages", nargs="+", type=int, required=True)
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(run_symbol_fallback(args)))


def add_auto_symbol_parser(subparsers) -> None:
    parser = subparsers.add_parser("symbols-auto-page", help="locate the equipment region by page content and retry UPS detection")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--page", type=int, required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--fallback", action="store_true")
    parser.set_defaults(handler=lambda args: print(run_auto_symbol_page(args)))


def add_symbol_parser(subparsers) -> None:
    parser = subparsers.add_parser("symbols", help="compare vector and rendered UPS glyph readers on development pages")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(run_symbol_experiment(args)))
    add_symbol_fallback_parser(subparsers)
