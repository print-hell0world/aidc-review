from __future__ import annotations

import argparse
from pathlib import Path

import pymupdf
from rapidocr_onnxruntime import RapidOCR

from .io import write_json
from .rendering import image_evidence, native_evidence

MATERIAL_KEYWORDS = ("桥架", "电缆", "WDZ", "YJY", "GYCT", "UPS")
RELATION_DPI = 120
# Page types follow the practice-page directory rows (8 = 一层母线配电平面图, 12 = 二层UPS电缆桥架布线平面图)
# and the series they belong to; both observation kinds run on every page, so a label never removes observations.
RELATION_PAGES = (
    (5, "busbar_plan"), (6, "busbar_plan"), (7, "busbar_plan"), (8, "busbar_plan"), (9, "busbar_plan"), (10, "busbar_plan"),
    (12, "cable_tray_plan"), (13, "cable_tray_plan"), (14, "cable_tray_plan"), (15, "cable_tray_plan"),
)


def is_material_text(text: str) -> bool:
    upper = text.upper()
    return any(keyword in upper for keyword in MATERIAL_KEYWORDS)


def observation_kinds(page_type: str) -> tuple[str, ...]:
    return ("busbar_relation", "native_material_text", "material_observation")


def busbar_observations(page: pymupdf.Page) -> list[dict]:
    observations = []
    seen = set()
    for drawing in page.get_cdrawings():
        rect = pymupdf.Rect(drawing["rect"])
        length = max(rect.width, rect.height)
        if length < 50:
            continue
        key = (round(rect.x0, 1), round(rect.y0, 1), round(rect.x1, 1), round(rect.y1, 1))
        if key in seen:
            continue
        seen.add(key)
        observations.append({
            "kind": "busbar_relation",
            "relation_type": "electrical_connection",
            "device_candidate": False,
            "length_pt": round(length, 3),
            "evidence": native_evidence(page, [rect.x0, rect.y0, rect.x1, rect.y1]),
        })
    return sorted(observations, key=lambda item: item["length_pt"], reverse=True)


def material_observations(engine: RapidOCR, page: pymupdf.Page, image_path: Path, dpi: int = RELATION_DPI) -> list[dict]:
    image_path.parent.mkdir(parents=True, exist_ok=True)
    pixmap = page.get_pixmap(dpi=dpi, alpha=False)
    pixmap.save(image_path)
    raw, elapsed = engine(str(image_path))
    observations = []
    for box, text, score in raw or []:
        if not is_material_text(text):
            continue
        xs = [float(point[0]) for point in box]
        ys = [float(point[1]) for point in box]
        observations.append({
            "kind": "material_observation",
            "material": "cable_tray_or_cable",
            "raw_text": str(text),
            "device_candidate": False,
            "reason_code": "CABLE_TRAY_MATERIAL_ONLY",
            "confidence": float(score),
            "evidence": image_evidence(page, [min(xs), min(ys), max(xs), max(ys)], dpi),
        })
    return observations


def readable_material_prefix(text: str) -> str | None:
    """The material keyword that appears first in the line, keeping a trailing hyphen (GYCT-)."""
    upper = text.upper()
    positions = [(upper.find(keyword), keyword) for keyword in MATERIAL_KEYWORDS if keyword in upper]
    if not positions:
        return None
    index, keyword = min(positions)
    return keyword + ("-" if upper[index + len(keyword):index + len(keyword) + 1] == "-" else "")


def native_material_observations(page: pymupdf.Page) -> list[dict]:
    """One observation per native text line that contains a material keyword; the spec after a GYCT-/UPS prefix is usually an unmapped AutoCAD font."""
    lines: dict[tuple, list] = {}
    for word in page.get_text("words", sort=False):
        lines.setdefault((word[5], word[6]), []).append(word)
    observations = []
    for words in lines.values():
        words.sort(key=lambda word: word[0])
        text = " ".join(str(word[4]) for word in words)
        if not is_material_text(text):
            continue
        xs = [word[0] for word in words] + [word[2] for word in words]
        ys = [word[1] for word in words] + [word[3] for word in words]
        observations.append({
            "kind": "native_material_text",
            "material": "cable_tray_or_cable",
            "raw_text": text,
            "readable_prefix": readable_material_prefix(text),
            "device_candidate": False,
            "reason_code": "CABLE_TRAY_MATERIAL_ONLY",
            "confidence": None,
            "evidence": native_evidence(page, [min(xs), min(ys), max(xs), max(ys)]),
        })
    return observations


def run_relations(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    engine = RapidOCR()
    results = {}
    with pymupdf.open(source) as document:
        for number, page_type in RELATION_PAGES:
            page = document[number - 1]
            kinds = observation_kinds(page_type)
            observations = []
            if "busbar_relation" in kinds:
                observations.extend(busbar_observations(page))
            if "native_material_text" in kinds:
                observations.extend(native_material_observations(page))
            if "material_observation" in kinds:
                observations.extend(material_observations(engine, page, output / "pages" / f"p{number:03d}-dpi{RELATION_DPI}.png"))
            results[number] = {"page_type": page_type, "observation_kinds": list(kinds), "observation_count": len(observations), "observations": observations, "device_candidates_created": 0}
            write_json(output / f"p{number:03d}-relations.json", results[number])
    write_json(output / "relation-results.json", results)
    return results


def add_relations_parser(subparsers) -> None:
    parser = subparsers.add_parser("relations", help="record busbar relationships and bridge materials without creating device candidates")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print({number: {"page_type": item["page_type"], "observation_count": item["observation_count"], "device_candidates_created": item["device_candidates_created"]} for number, item in run_relations(args).items()}))
