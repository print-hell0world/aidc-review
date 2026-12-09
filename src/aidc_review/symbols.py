from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image

from .config import DEVELOPMENT_PAGES
from .io import write_json
from .rendering import displayed_box, image_evidence, native_evidence, pdf_bbox_to_image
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


@dataclass(frozen=True)
class CirclePairSpec:
    """Two equal bezier circles stacked with partial overlap (delta over star): a transformer glyph."""

    name: str
    diameter_pt: tuple[float, float]
    overlap: tuple[float, float]
    max_x_shift_ratio: float = 0.15


@dataclass(frozen=True)
class CrossMarkSpec:
    """Two crossing diagonal segments on a conductor: a breaker / switch mark; only marks inside a group box are labelled in_group."""

    name: str
    size_pt: tuple[float, float]


@dataclass(frozen=True)
class RingSpec:
    """A polygonal ring (many short segments) containing a smaller ring: a generator glyph."""

    name: str
    diameter_pt: tuple[float, float]
    min_segments: int
    inner_ratio: tuple[float, float]
    aspect_tolerance: float = 0.15


TRANSFORMER_GLYPH = CirclePairSpec("transformer", (5.5, 7.5), (0.5, 1.0))
BREAKER_GLYPH = CrossMarkSpec("breaker", (1.2, 2.8))
GENERATOR_GLYPH = RingSpec("generator", (25, 40), 24, (0.6, 0.9))
NAMED_GLYPHS = (UPS_GLYPH, TRANSFORMER_GLYPH, BREAKER_GLYPH, GENERATOR_GLYPH)
# Reference rectangles the rendered templates are cut from (development pages only).
TEMPLATE_REFERENCES = {
    "ups": (17, pymupdf.Rect(755.4, 1179.28, 774.0, 1221.64)),
    "transformer": (17, pymupdf.Rect(1039.2, 1142.08, 1045.8, 1153.96)),
    "generator": (22, pymupdf.Rect(546.0, 503.8, 580.92, 534.52)),
}
TEMPLATE_KINDS = ("ups", "transformer", "generator")  # breaker marks are too small to template; OCR labels corroborate them instead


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


def composite_glyphs(page: pymupdf.Page, drawings: list[dict] | None = None, max_outer_pt: float = 400.0) -> list[dict]:
    """Every closed shape that fully contains at least one smaller closed shape, regardless of equipment type."""
    shapes = closed_shapes(page.get_cdrawings() if drawings is None else drawings)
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


def bezier_circles(drawings: list[dict], diameter: tuple[float, float]) -> list[pymupdf.Rect]:
    circles = []
    for drawing in drawings:
        items = drawing.get("items") or []
        if len(items) != 4 or any(item[0] != "c" for item in items):
            continue
        rect = pymupdf.Rect(drawing["rect"])
        if diameter[0] <= rect.width <= diameter[1] and abs(rect.width - rect.height) <= 0.5:
            circles.append(rect)
    return circles


def polygon_rings(drawings: list[dict], spec: RingSpec, diameter: tuple[float, float] | None = None) -> list[tuple[pymupdf.Rect, int]]:
    lower, upper = diameter or spec.diameter_pt
    rings = []
    for drawing in drawings:
        items = drawing.get("items") or []
        if len(items) < spec.min_segments or any(item[0] != "l" for item in items):
            continue
        rect = pymupdf.Rect(drawing["rect"])
        if not (lower <= rect.width <= upper):
            continue
        if abs(rect.width / rect.height - 1) > spec.aspect_tolerance:
            continue
        rings.append((rect, len(items)))
    return rings


def contained(inner: pymupdf.Rect, outer: pymupdf.Rect) -> bool:
    return inner.x0 >= outer.x0 - 0.1 and inner.x1 <= outer.x1 + 0.1 and inner.y0 >= outer.y0 - 0.1 and inner.y1 <= outer.y1 + 0.1


def _small_paths_inside(drawings: list[dict], box: pymupdf.Rect) -> int:
    return sum(1 for drawing in drawings if pymupdf.Rect(drawing["rect"]).width < box.width * 0.9 and contained(pymupdf.Rect(drawing["rect"]), box))


def circle_pair_glyphs(drawings: list[dict], spec: CirclePairSpec) -> list[dict]:
    circles = bezier_circles(drawings, spec.diameter_pt)
    found = []
    for upper in circles:
        for lower in circles:
            if upper is lower or lower.y0 < upper.y0:
                continue
            d = upper.width
            if abs(upper.x0 - lower.x0) > d * spec.max_x_shift_ratio or abs(upper.width - lower.width) > 0.5:
                continue
            offset = (lower.y0 - upper.y0) / d
            if not (spec.overlap[0] <= offset <= spec.overlap[1]):
                continue
            box = upper | lower
            found.append({"kind": spec.name, "spec": spec.name, "rect": box, "inner_count": _small_paths_inside(drawings, box), "circles": [upper, lower]})
    return found


def cross_mark_glyphs(drawings: list[dict], spec: CrossMarkSpec, group_boxes: list[tuple[float, float, float, float]] | None = None) -> list[dict]:
    diagonals: dict[tuple, int] = {}
    for drawing in drawings:
        items = drawing.get("items") or []
        if len(items) != 1 or items[0][0] != "l":
            continue
        rect = pymupdf.Rect(drawing["rect"])
        if not (spec.size_pt[0] <= rect.width <= spec.size_pt[1] and spec.size_pt[0] <= rect.height <= spec.size_pt[1]):
            continue
        if abs(rect.width - rect.height) > 0.3:
            continue
        (x0, y0), (x1, y1) = items[0][1], items[0][2]
        if not (abs(x1 - x0) > rect.width * 0.9 and abs(y1 - y0) > rect.height * 0.9):
            continue  # must run corner to corner
        key = (round(rect.x0, 1), round(rect.y0, 1), round(rect.x1, 1), round(rect.y1, 1))
        diagonals[key] = diagonals.get(key, 0) + 1
    found = []
    for key, count in diagonals.items():
        if count < 2:
            continue
        rect = pymupdf.Rect(key)
        center = ((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
        in_group = any(box[0] <= center[0] <= box[2] and box[1] <= center[1] <= box[3] for box in (group_boxes or []))
        found.append({"kind": spec.name, "spec": spec.name, "rect": rect, "inner_count": 0, "center": center, "in_group": in_group})
    return sorted(found, key=lambda item: (item["center"][1], item["center"][0]))


def ring_glyphs(drawings: list[dict], spec: RingSpec) -> list[dict]:
    rings = polygon_rings(drawings, spec)
    inner_pool = polygon_rings(drawings, spec, (spec.diameter_pt[0] * spec.inner_ratio[0], spec.diameter_pt[1]))
    found = []
    for outer, segments in rings:
        inners = [rect for rect, _ in inner_pool if contained(rect, outer) and spec.inner_ratio[0] <= rect.width / outer.width <= spec.inner_ratio[1]]
        if not inners:
            continue
        found.append({"kind": spec.name, "spec": spec.name, "rect": outer, "inner_count": len(inners), "segments": segments})
    return found


def glyph_candidates(page: pymupdf.Page, spec, drawings: list[dict] | None = None, group_boxes: list[tuple[float, float, float, float]] | None = None) -> list[dict]:
    """R1 for a named glyph spec: vector shape features only, no text, no rendering."""
    drawings = page.get_cdrawings() if drawings is None else drawings
    if isinstance(spec, GlyphSpec):
        return match_spec(composite_glyphs(page, drawings), spec)
    if isinstance(spec, CirclePairSpec):
        return circle_pair_glyphs(drawings, spec)
    if isinstance(spec, CrossMarkSpec):
        return cross_mark_glyphs(drawings, spec, group_boxes)
    if isinstance(spec, RingSpec):
        return ring_glyphs(drawings, spec)
    raise TypeError(f"unknown glyph spec: {spec!r}")


BREAKER_LABEL = re.compile(r"^(KB|QF|AF|KF|K)[A-Z]?\d{0,3}", re.I)
BREAKER_TOKENS = re.compile(r"(KB|QF|AF|KF)\d{1,2}", re.I)
CODE_ROW = re.compile(r"[A-Z]{1,2}\d{1,2}", re.I)
TRANSFORMER_TEXT = re.compile(r"(-TR\d|[0-9]\s*kV\s*A)|TR\d{2}", re.I)
ADJACENT_TEXT_PT = {"breaker": 25.0, "transformer": 60.0}


def _center(rect: pymupdf.Rect) -> tuple[float, float]:
    return ((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)


def attach_adjacent_labels(candidates: list[dict], ocr_items: list[dict]) -> None:
    """Attach nearby OCR text (unrotated top-left pt) to breaker and transformer candidates; text is corroboration, not identity."""
    for candidate in candidates:
        kind = candidate["kind"]
        if kind not in ADJACENT_TEXT_PT:
            continue
        center = candidate.get("center") or _center(candidate["rect"])
        matches = []
        for item in ocr_items:
            text = str(item["text"]).strip()
            rect = pymupdf.Rect(item["rect"])
            if kind == "breaker":
                code = re.sub(r"^[^A-Za-z0-9]+", "", text)
                matched = bool(BREAKER_LABEL.match(code)) or len(BREAKER_TOKENS.findall(code)) >= 2 or len(CODE_ROW.findall(code)) >= 3
            else:
                matched = bool(TRANSFORMER_TEXT.search(text)) and "UPS" not in text.upper()
            if not matched:
                continue
            distance = max(abs(_center(rect)[0] - center[0]), abs(_center(rect)[1] - center[1]))
            if distance <= ADJACENT_TEXT_PT[kind]:
                matches.append((distance, item))
        matches.sort(key=(lambda pair: (pair[1]["rect"].y0, pair[1]["rect"].x0)) if kind == "transformer" else (lambda pair: pair[0]))
        candidate["adjacent_texts"] = [str(item["text"]).strip() for _, item in matches]
        candidate["adjacent_ocr"] = [{"text": str(item["text"]).strip(), "score": float(item["score"]), "rect": [item["rect"].x0, item["rect"].y0, item["rect"].x1, item["rect"].y1], "evidence": item.get("evidence")} for _, item in matches]


GROUP_SIZE_PT = (260, 90)


def group_boxes_from_glyphs(glyphs: list[dict], size: tuple[int, int] = GROUP_SIZE_PT, tolerance: float = 15.0, min_inner: int = 20) -> list[tuple[float, float, float, float]]:
    """Composite glyphs the size of one transformer-plus-UPS group; used only to mark which breaker marks sit inside a group."""
    boxes = []
    for glyph in glyphs:
        rect = glyph["rect"]
        if abs(rect.width - size[0]) <= tolerance and abs(rect.height - size[1]) <= tolerance and glyph["inner_count"] >= min_inner:
            boxes.append((rect.x0, rect.y0, rect.x1, rect.y1))
    return boxes


def glyph_candidate(page: pymupdf.Page, glyph: dict) -> dict:
    rect = glyph["rect"]
    evidence = native_evidence(page, [rect.x0, rect.y0, rect.x1, rect.y1])
    return {"kind": glyph["kind"], "bbox": evidence["bbox"], "inner_count": glyph["inner_count"], "evidence": evidence}


def vector_ups_candidates(page: pymupdf.Page) -> list[dict]:
    return [glyph_candidate(page, glyph) for glyph in match_spec(composite_glyphs(page), UPS_GLYPH)]


def template_from_page(page: pymupdf.Page, output: Path) -> Path:
    number, reference = TEMPLATE_REFERENCES["ups"]
    if page.number + 1 != number:
        raise ValueError("development UPS reference rectangle not found")
    return _save_template(page, reference, output)


def template_from_reference(document: pymupdf.Document, kind: str, output: Path) -> Path:
    """Cut the rendered template of a named glyph from its development-page reference rectangle."""
    if kind not in TEMPLATE_REFERENCES:
        raise ValueError(f"no template reference for {kind}")
    number, reference = TEMPLATE_REFERENCES[kind]
    return _save_template(document[number - 1], reference, output)


def _save_template(page: pymupdf.Page, reference: pymupdf.Rect, output: Path) -> Path:
    clip = pymupdf.Rect(reference.x0 - 1, reference.y0 - 1, reference.x1 + 1, reference.y1 + 1)
    pixmap = page.get_pixmap(dpi=150, clip=clip, alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    return output


def load_templates(document: pymupdf.Document, kinds: list[str], output: Path) -> dict[str, np.ndarray]:
    templates = {}
    for kind in kinds:
        if kind in TEMPLATE_KINDS:
            templates[kind] = cv2.imread(str(template_from_reference(document, kind, output / f"{kind}-template.png")))
    return templates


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
    return render_template_candidates(page, "ups", template, dpi, detail_box)


BAND_PX = 2500  # template matching renders the region in horizontal bands so big plan pages never hold a full-page float map


def render_template_candidates(page: pymupdf.Page, kind: str, template: np.ndarray, dpi: int, detail_box: tuple[int, int, int, int], scales: tuple[float, ...] = TEMPLATE_SCALES) -> list[dict]:
    """R2: rendered template matching over a displayed-pixel region; bands overlap by the largest template height and IoU-NMS removes duplicates."""
    x0, y0, x1, y1 = detail_box
    template_gray = cv2.cvtColor(template, cv2.COLOR_RGB2GRAY)
    overlap = int(template.shape[0] * max(scales)) + 2
    scale_pt = 72.0 / dpi
    candidates = []
    band_top = y0
    while band_top < y1:
        band_bottom = min(y1, band_top + BAND_PX + overlap)
        clip = pymupdf.Rect(x0 * scale_pt, band_top * scale_pt, x1 * scale_pt, band_bottom * scale_pt)
        pixmap = page.get_pixmap(dpi=dpi, clip=clip, alpha=False)
        gray = cv2.cvtColor(np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3), cv2.COLOR_RGB2GRAY)
        for scale in scales:
            scaled = cv2.resize(template_gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            h, w = scaled.shape[:2]
            if h >= gray.shape[0] or w >= gray.shape[1]:
                continue
            matched = cv2.matchTemplate(gray, scaled, cv2.TM_CCOEFF_NORMED)
            radius = max(1, min(h, w) // 4)
            for peak in template_peaks(matched, TEMPLATE_THRESHOLD, TEMPLATE_PEAK_CAP, radius):
                x, y = peak["x"], peak["y"]
                bbox = [x0 + x, band_top + y, x0 + x + w, band_top + y + h]
                candidates.append({"kind": kind, "bbox": bbox, "score": peak["score"], "scale": scale, "evidence": image_evidence(page, bbox, dpi)})
        band_top += BAND_PX
        if band_bottom >= y1:
            break
    return non_max_suppression(candidates)


def displayed_size_px(page: pymupdf.Page, dpi: int) -> tuple[int, int]:
    """Rendered size of the displayed page without rendering it."""
    return (int(round(page.rect.width * dpi / 72.0)), int(round(page.rect.height * dpi / 72.0)))


def region_pixels(page: pymupdf.Page, size: tuple[int, int], mode: str) -> tuple[tuple[int, int, int, int], dict]:
    if mode == "detail":
        return crop_box_from_relative(size[0], size[1]), {"mode": mode, "relative": DETAIL_RELATIVE_FULL}
    if mode == "full":
        return (0, 0, size[0], size[1]), {"mode": mode}
    if mode == "auto":
        location = locate_equipment_region(page)
        return pdf_rect_to_pixel_box(page, location["box"], SYMBOL_DPI), {"mode": mode, **location}
    raise ValueError(f"unknown region mode: {mode}")


LABEL_OCR_DPI = 360


def bbox_iou(a: list[float], b: list[float]) -> float:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if not inter:
        return 0.0
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    return inter / (area(a) + area(b) - inter)


def group_ocr_items(page: pymupdf.Page, engine, group_boxes: list[tuple[float, float, float, float]], scratch: Path, dpi: int = LABEL_OCR_DPI) -> list[dict]:
    """OCR each group box once and return text items in unrotated top-left pt; corroboration only. Clips are given in displayed coordinates."""
    items = []
    crop = page.cropbox
    scratch.mkdir(parents=True, exist_ok=True)
    for box in group_boxes:
        box_bl = [box[0] - crop.x0, crop.height - (box[3] - crop.y0), box[2] - crop.x0, crop.height - (box[1] - crop.y0)]
        clip_disp = displayed_box(page, box_bl, 72)
        clip = pymupdf.Rect(clip_disp)
        pixmap = page.get_pixmap(dpi=dpi, clip=clip, alpha=False)
        if pixmap.width < 1 or pixmap.height < 1:
            continue
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        image_path = scratch / f"p{page.number + 1:03d}-group-{int(box[0])}-{int(box[1])}.png"
        image.save(image_path)
        raw, _ = engine(str(image_path))
        origin = (clip_disp[0] * dpi / 72.0, clip_disp[1] * dpi / 72.0)
        for detections in raw or []:
            points, text, score = detections[0], detections[1], detections[2]
            xs = [float(point[0]) + origin[0] for point in points]
            ys = [float(point[1]) + origin[1] for point in points]
            evidence = image_evidence(page, [min(xs), min(ys), max(xs), max(ys)], dpi)
            bb = evidence["bbox"]
            rect = pymupdf.Rect(bb[0] + crop.x0, crop.y0 + crop.height - bb[3], bb[2] + crop.x0, crop.y0 + crop.height - bb[1])
            items.append({"text": str(text), "score": float(score), "rect": rect, "evidence": evidence})
    return items


def run_symbol_experiment(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    numbers = [int(value) for value in args.pages] if args.pages else list(range(17, 23))
    unknown = [number for number in numbers if number not in DEVELOPMENT_PAGES]
    if unknown:
        raise ValueError(f"symbol experiment only accepts development pages, got {unknown}")
    mode = args.region
    kinds = list(args.specs) if args.specs else [spec.name for spec in NAMED_GLYPHS]
    engine = None  # the OCR models are loaded lazily: dense plan pages have no group boxes and never need them
    with pymupdf.open(source) as document:
        templates = load_templates(document, kinds, output)
        pages = {}
        for number in numbers:
            page = document[number - 1]
            drawings = page.get_cdrawings()
            glyphs = composite_glyphs(page, drawings)
            clusters = cluster_glyphs(glyphs)
            groups = group_boxes_from_glyphs(glyphs)
            region_px, region_info = region_pixels(page, displayed_size_px(page, SYMBOL_DPI), mode)
            specs = {}
            r1 = {}
            for spec in NAMED_GLYPHS:
                if spec.name not in kinds:
                    continue
                found = glyph_candidates(page, spec, drawings, groups)
                if spec.name in ("breaker", "transformer") and groups:
                    if engine is None:
                        from rapidocr_onnxruntime import RapidOCR
                        engine = RapidOCR()
                    ocr_items = group_ocr_items(page, engine, groups, output / "label-ocr")
                    attach_adjacent_labels(found, ocr_items)
                r1[spec.name] = [_spec_candidate(page, item) for item in found]
            del drawings  # the raw vector list is the largest object on dense plan pages; free it before rendering
            for spec in NAMED_GLYPHS:
                if spec.name not in kinds:
                    continue
                vector_all = r1[spec.name]
                vector = [item for item in vector_all if _inside_region(_center_px(page, item["evidence"]["bbox"], SYMBOL_DPI), region_px)]
                render = render_template_candidates(page, spec.name, templates[spec.name], SYMBOL_DPI, region_px) if spec.name in templates else []
                for item in vector:
                    item["corroborated_by_template"] = any(bbox_iou(item["bbox"], match["evidence"]["bbox"]) >= 0.3 for match in render)
                specs[spec.name] = {"vector_count_page": len(vector_all), "vector_count": len(vector), "render_count": len(render), "vector": vector, "render": render,
                                    "corroborated": sum(1 for item in vector if item["corroborated_by_template"]),
                                    "with_adjacent_text": sum(1 for item in vector if item.get("adjacent_texts")),
                                    "in_group": sum(1 for item in vector if item.get("in_group"))}
            ups = specs.get("ups", {"vector_count_page": 0, "vector_count": 0, "render_count": 0, "vector": [], "render": []})
            pages[number] = {
                "region": {**region_info, "pixel_box": region_px, "render_dpi": SYMBOL_DPI},
                "composite_glyph_count": len(glyphs), "clusters": clusters, "group_boxes": [list(box) for box in groups],
                "specs": {name: {key: value for key, value in item.items() if key not in ("vector", "render")} for name, item in specs.items()},
                "vector_count_page": ups["vector_count_page"], "vector_count": ups["vector_count"], "render_count": ups["render_count"],
                "vector": ups["vector"], "render": ups["render"],
                "candidates": {name: {"vector": item["vector"], "render": item["render"]} for name, item in specs.items()},
            }
            write_json(output / f"p{number:03d}-symbols.json", pages[number])
    write_json(output / "symbol-results.json", pages)
    return pages


def _spec_candidate(page: pymupdf.Page, item: dict) -> dict:
    rect = item["rect"]
    evidence = native_evidence(page, [rect.x0, rect.y0, rect.x1, rect.y1])
    candidate = {"kind": item["kind"], "bbox": evidence["bbox"], "inner_count": item.get("inner_count", 0), "evidence": evidence}
    for key in ("adjacent_texts", "in_group", "segments"):
        if key in item:
            candidate[key] = item[key]
    if item.get("adjacent_ocr"):
        candidate["adjacent_evidence"] = [entry["evidence"] for entry in item["adjacent_ocr"]]
    return candidate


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
        pixel_box, location = region_pixels(page, displayed_size_px(page, SYMBOL_DPI), "auto")
        vector = [item for item in vector_all if _inside_region(_center_px(page, item["evidence"]["bbox"], SYMBOL_DPI), pixel_box)]
        render = render_ups_candidates(page, template, SYMBOL_DPI, pixel_box)
        pixmap = page.get_pixmap(dpi=SYMBOL_DPI, clip=pymupdf.Rect(pixel_box[0] * 72.0 / SYMBOL_DPI, pixel_box[1] * 72.0 / SYMBOL_DPI, pixel_box[2] * 72.0 / SYMBOL_DPI, pixel_box[3] * 72.0 / SYMBOL_DPI), alpha=False)
        pixmap.save(output / "auto-region.png")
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
    parser.add_argument("--specs", nargs="+", choices=[spec.name for spec in NAMED_GLYPHS], help="named glyph specs to run; default all")
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print({number: {name: (item["vector_count"], item["render_count"]) for name, item in page["specs"].items()} for number, page in run_symbol_experiment(args).items()}))
    add_symbol_fallback_parser(subparsers)
