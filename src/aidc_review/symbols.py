from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image

from .config import DEVELOPMENT_PAGES
from .io import write_json
from .rendering import image_evidence, native_evidence, pdf_bbox_to_image
from .round8_labels import DETAIL_RELATIVE_FULL, crop_box_from_relative

EXPECTED_UPS_PER_DETAIL = 10
SYMBOL_DPI = 150
TEMPLATE_SCALES = (0.35, 0.5, 0.65, 0.85, 0.95, 1.0, 1.05, 1.15)
TEMPLATE_THRESHOLD = 0.74
TEMPLATE_PEAK_CAP = 5000
REGION_MODES = ("detail", "auto", "full")
CLOSED_SHAPE_OPS = ("qu", "re")
GRID_CELL_PT = 128.0


@dataclass(frozen=True)
class GlyphSpec:
    """A closed outer shape containing smaller closed shapes; a named glyph is one size band of that structure."""

    name: str
    width_pt: tuple[float, float]
    height_pt: tuple[float, float]
    aspect: tuple[float, float]
    min_inner: int
    inner_max_width_ratio: float = 0.75
    inner_max_height_ratio: float = 0.45
    inner_region_height_ratio: float = 0.72
    stroke_only: bool = True


UPS_GLYPH = GlyphSpec("ups", (16, 21), (38, 47), (0.36, 0.53), 1)


def rect_key(rect: pymupdf.Rect) -> tuple:
    return tuple(round(value, 2) for value in (rect.x0, rect.y0, rect.x1, rect.y1))


def dedupe_rects(rects: list[pymupdf.Rect]) -> list[pymupdf.Rect]:
    unique = {}
    for rect in rects:
        unique.setdefault(rect_key(rect), rect)
    return list(unique.values())


def closed_shapes(drawings: list[dict]) -> list[tuple[pymupdf.Rect, str]]:
    shapes = []
    for drawing in drawings:
        items = drawing.get("items") or []
        if not items or items[0][0] not in CLOSED_SHAPE_OPS:
            continue
        rect = pymupdf.Rect(drawing["rect"])
        if rect.width < 1 or rect.height < 1:
            continue
        shapes.append((rect, drawing["type"]))
    return shapes


def composite_glyphs(page: pymupdf.Page, max_outer_pt: float = 400.0) -> list[dict]:
    """Every closed shape that fully contains at least one smaller closed shape, regardless of equipment type."""
    shapes = closed_shapes(page.get_cdrawings())
    grid: dict[tuple[int, int], list[pymupdf.Rect]] = {}
    for rect, _ in shapes:
        grid.setdefault((int(rect.x0 // GRID_CELL_PT), int(rect.y0 // GRID_CELL_PT)), []).append(rect)
    glyphs = []
    seen = set()
    for rect, kind in shapes:
        if max(rect.width, rect.height) > max_outer_pt or rect_key(rect) in seen:
            continue
        inners = []
        for cx in range(int(rect.x0 // GRID_CELL_PT), int(rect.x1 // GRID_CELL_PT) + 1):
            for cy in range(int(rect.y0 // GRID_CELL_PT), int(rect.y1 // GRID_CELL_PT) + 1):
                for inner in grid.get((cx, cy), []):
                    if inner is rect or inner.width >= rect.width * 0.9 or inner.height >= rect.height * 0.9:
                        continue
                    if inner.x0 >= rect.x0 and inner.x1 <= rect.x1 and inner.y0 >= rect.y0 and inner.y1 <= rect.y1:
                        inners.append(inner)
        if inners:
            seen.add(rect_key(rect))
            glyphs.append({"rect": rect, "type": kind, "inners": dedupe_rects(inners), "inner_count": len(dedupe_rects(inners))})
    return glyphs


def match_spec(glyphs: list[dict], spec: GlyphSpec) -> list[dict]:
    matched = []
    for glyph in glyphs:
        rect = glyph["rect"]
        if spec.stroke_only and glyph["type"] != "s":
            continue
        if not (spec.width_pt[0] <= rect.width <= spec.width_pt[1] and spec.height_pt[0] <= rect.height <= spec.height_pt[1]):
            continue
        if not (spec.aspect[0] <= rect.width / rect.height <= spec.aspect[1]):
            continue
        qualifying = [
            inner for inner in glyph["inners"]
            if inner.width <= rect.width * spec.inner_max_width_ratio
            and inner.height <= rect.height * spec.inner_max_height_ratio
            and inner.y0 >= rect.y0 and inner.y1 <= rect.y0 + rect.height * spec.inner_region_height_ratio
        ]
        if len(qualifying) < spec.min_inner:
            continue
        matched.append({"kind": spec.name, "spec": spec.name, "rect": rect, "inners": qualifying, "inner_count": len(qualifying)})
    return matched


def cluster_glyphs(glyphs: list[dict]) -> list[dict]:
    """Group composite glyphs by 10 pt size band and inner count so symbol types can be counted before anyone names them."""
    buckets = {}
    for glyph in glyphs:
        rect = glyph["rect"]
        size = (int(round(rect.width / 10.0)) * 10, int(round(rect.height / 10.0)) * 10)
        key = (size, glyph["inner_count"])
        bucket = buckets.setdefault(key, {"size_pt": size, "inner_count": glyph["inner_count"], "count": 0, "sample_rect": [rect.x0, rect.y0, rect.x1, rect.y1]})
        bucket["count"] += 1
    return sorted(buckets.values(), key=lambda item: (-item["count"], -item["size_pt"][0] * item["size_pt"][1], item["size_pt"], item["inner_count"]))


def glyph_candidate(page: pymupdf.Page, glyph: dict) -> dict:
    rect = glyph["rect"]
    evidence = native_evidence(page, [rect.x0, rect.y0, rect.x1, rect.y1])
    return {"kind": glyph["kind"], "bbox": evidence["bbox"], "inner_count": glyph["inner_count"], "evidence": evidence}


def vector_ups_candidates(page: pymupdf.Page) -> list[dict]:
    return [glyph_candidate(page, glyph) for glyph in match_spec(composite_glyphs(page), UPS_GLYPH)]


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


def region_pixels(page: pymupdf.Page, pixmap: pymupdf.Pixmap, mode: str) -> tuple[tuple[int, int, int, int], dict]:
    if mode == "detail":
        return crop_box_from_relative(pixmap.width, pixmap.height), {"mode": mode, "relative": DETAIL_RELATIVE_FULL}
    if mode == "full":
        return (0, 0, pixmap.width, pixmap.height), {"mode": mode}
    if mode == "auto":
        location = locate_equipment_region(page)
        return pdf_rect_to_pixel_box(page, location["box"], SYMBOL_DPI), {"mode": mode, **location}
    raise ValueError(f"unknown region mode: {mode}")


def run_symbol_experiment(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    numbers = [int(value) for value in args.pages] if args.pages else list(range(17, 23))
    unknown = [number for number in numbers if number not in DEVELOPMENT_PAGES]
    if unknown:
        raise ValueError(f"symbol experiment only accepts development pages, got {unknown}")
    mode = args.region
    with pymupdf.open(source) as document:
        template_path = template_from_page(document[16], output / "ups-template.png")
        template = cv2.imread(str(template_path))
        pages = {}
        for number in numbers:
            page = document[number - 1]
            glyphs = composite_glyphs(page)
            clusters = cluster_glyphs(glyphs)
            vector_all = [glyph_candidate(page, glyph) for glyph in match_spec(glyphs, UPS_GLYPH)]
            pixmap = page.get_pixmap(dpi=SYMBOL_DPI, alpha=False)
            region_px, region_info = region_pixels(page, pixmap, mode)
            vector = [item for item in vector_all if _inside_region(_center_px(page, item["evidence"]["bbox"], SYMBOL_DPI), region_px)]
            render = render_ups_candidates(page, template, SYMBOL_DPI, region_px)
            pages[number] = {
                "region": {**region_info, "pixel_box": region_px, "render_dpi": SYMBOL_DPI},
                "composite_glyph_count": len(glyphs), "clusters": clusters,
                "vector_count_page": len(vector_all), "vector_count": len(vector), "render_count": len(render),
                "vector": vector, "render": render,
            }
            write_json(output / f"p{number:03d}-symbols.json", pages[number])
    write_json(output / "symbol-results.json", pages)
    return pages


def _center_px(page: pymupdf.Page, bbox_pdf_pt_bl: list[float], dpi: int) -> tuple[float, float]:
    x0, y0, x1, y1 = pdf_bbox_to_image(page, bbox_pdf_pt_bl, dpi)
    return ((x0 + x1) / 2, (y0 + y1) / 2)


def _inside_region(center: tuple[float, float], region_px: tuple[int, int, int, int]) -> bool:
    return region_px[0] <= center[0] <= region_px[2] and region_px[1] <= center[1] <= region_px[3]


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
    return {**best, "candidates": [dict(candidate) for candidate in candidates]}


def pdf_box_to_pixels(box: tuple[int, int, int, int], dpi: int) -> tuple[int, int, int, int]:
    return tuple(int(round(value * dpi / 72.0)) for value in box)


def pdf_rect_to_pixel_box(page: pymupdf.Page, rect: tuple[float, float, float, float], dpi: int) -> tuple[int, int, int, int]:
    """Map an unrotated PDF-point rectangle to displayed pixels, following the page rotation."""
    scale = dpi / 72.0
    points = []
    for x, y in ((rect[0], rect[1]), (rect[2], rect[3])):
        rotated = pymupdf.Point(x - page.cropbox.x0, y - page.cropbox.y0) * page.rotation_matrix
        points.append((rotated.x * scale, rotated.y * scale))
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys))))


def run_auto_symbol_page(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    number = args.page
    if number not in DEVELOPMENT_PAGES:
        raise ValueError(f"automatic region recovery only accepts development pages, got {number}")
    with pymupdf.open(source) as document:
        page = document[number - 1]
        template_path = template_from_page(document[16], output / "ups-template.png")
        template = cv2.imread(str(template_path))
        glyphs = composite_glyphs(page)
        vector_all = [glyph_candidate(page, glyph) for glyph in match_spec(glyphs, UPS_GLYPH)]
        pixmap = page.get_pixmap(dpi=SYMBOL_DPI, alpha=False)
        pixel_box, location = region_pixels(page, pixmap, "auto")
        vector = [item for item in vector_all if _inside_region(_center_px(page, item["evidence"]["bbox"], SYMBOL_DPI), pixel_box)]
        render = render_ups_candidates(page, template, SYMBOL_DPI, pixel_box)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        image.crop(pixel_box).save(output / "auto-region.png")
        write_json(output / "auto-region-result.json", {"page": number, "location": {**location, "pixel_box": pixel_box}, "composite_glyph_count": len(glyphs), "clusters": cluster_glyphs(glyphs), "vector_count_page": len(vector_all), "vector_count": len(vector), "render_count": len(render), "vector": vector, "render": render})
        result = {"location": {**location, "pixel_box": pixel_box}, "vector_count_page": len(vector_all), "vector_count": len(vector), "render_count": len(render)}
        if args.fallback:
            from .system_region import glm_system
            fallback = glm_system(output / "auto-region.png", page, pixel_box, SYMBOL_DPI)
            write_json(output / "auto-region-fallback.json", fallback)
            result["fallback"] = fallback
    return result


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
    parser.add_argument("--pages", nargs="+", type=int)
    parser.add_argument("--region", choices=REGION_MODES, default="detail")
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print({number: {"vector_count": item["vector_count"], "render_count": item["render_count"]} for number, item in run_symbol_experiment(args).items()}))
    add_symbol_fallback_parser(subparsers)
