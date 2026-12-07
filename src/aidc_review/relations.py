from __future__ import annotations

import argparse
from pathlib import Path

import pymupdf
from rapidocr_onnxruntime import RapidOCR

from .io import write_json
from .rendering import image_evidence

MATERIAL_KEYWORDS = ("桥架", "电缆", "WDZ", "YJY", "GYCT", "UPS")


def is_material_text(text: str) -> bool:
    upper = text.upper()
    return any(keyword in upper for keyword in MATERIAL_KEYWORDS)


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
            "evidence": image_evidence(page, [rect.x0, rect.y0, rect.x1, rect.y1], 72),
        })
    return sorted(observations, key=lambda item: item["length_pt"], reverse=True)


def material_observations(engine: RapidOCR, page: pymupdf.Page, dpi: int = 120) -> list[dict]:
    image_path = Path(f"/tmp/opencode/aidc-relations-p{page.number + 1:03d}.png")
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


def run_relations(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    engine = RapidOCR()
    results = {}
    with pymupdf.open(source) as document:
        for number in list(range(5, 11)) + list(range(12, 16)):
            page = document[number - 1]
            if number <= 10:
                observations = busbar_observations(page)
                page_type = "busbar_relation_only"
            else:
                observations = material_observations(engine, page)
                page_type = "bridge_material_only"
            results[number] = {"page_type": page_type, "observation_count": len(observations), "observations": observations, "device_candidates_created": 0}
            write_json(output / f"p{number:03d}-relations.json", results[number])
    write_json(output / "relation-results.json", results)
    return results


def add_relations_parser(subparsers) -> None:
    parser = subparsers.add_parser("relations", help="record busbar relationships and bridge materials without creating device candidates")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(run_relations(args)))
