from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pymupdf
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

from .config import PRACTICE_PAGES
from .io import write_json

TITLE_TRUTH = {
    8: {"sheet_no": "01-DE-D109", "title": "一层母线配电平面图", "subitem": "01", "stage": "施工图"},
    12: {"sheet_no": "01-DE-D113", "title": "二层UPS电缆桥架布线平面图", "subitem": "01", "stage": "施工图"},
    17: {"sheet_no": "01-DE-G102", "title": "总体供电系统接线示意图(二)", "subitem": "01", "stage": "施工图"},
    22: {"sheet_no": "01-DE-G107", "title": "总体供电系统接线示意图(七)", "subitem": "01", "stage": "施工图"},
}


def normalize_text(value: str) -> str:
    return "".join(value.upper().translate(str.maketrans({"（": "(", "）": ")", "：": ":", "－": "-"})).split())


def evaluate_fields(texts: list[str], truth: dict) -> dict:
    combined = normalize_text("".join(texts))
    normalized_lines = [normalize_text(text) for text in texts]
    return {
        "sheet_no": normalize_text(truth["sheet_no"]) in combined,
        "title": normalize_text(truth["title"]) in combined,
        "subitem": truth["subitem"] in normalized_lines,
        "stage": normalize_text(truth["stage"]) in combined,
    }


def crop_title_region(image: Image.Image, rotation: int) -> Image.Image:
    w, h = image.size
    relative = (0.0, 0.78, 0.28, 1.0) if rotation == 90 else (0.80, 0.52, 1.0, 1.0)
    box = (int(relative[0] * w), int(relative[1] * h), int(relative[2] * w), int(relative[3] * h))
    return image.crop(box)


def run_title_region_experiment(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    pages = PRACTICE_PAGES if not args.pages else tuple(int(x) for x in args.pages.split(","))
    if any(page not in PRACTICE_PAGES for page in pages):
        raise ValueError("title-region experiment only accepts registered practice pages")
    dpis = [int(x) for x in args.dpis.split(",")]
    rotations = [int(x) for x in args.rotations.split(",")]
    engine = RapidOCR()
    all_results = []
    with pymupdf.open(source) as document:
        for number in pages:
            page = document[number - 1]
            page_results = []
            for dpi in dpis:
                pixmap = page.get_pixmap(dpi=dpi, alpha=False)
                full = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
                region = crop_title_region(full, page.rotation)
                base_path = output / f"p{number:03d}-dpi{dpi}-title.png"
                region.save(base_path)
                for rotation in rotations:
                    started = time.monotonic()
                    rotated = region.rotate(rotation, expand=True)
                    image_path = output / f"p{number:03d}-dpi{dpi}-rot{rotation}.png"
                    rotated.save(image_path)
                    raw, elapsed = engine(str(image_path))
                    texts = [str(item[1]) for item in (raw or [])]
                    fields = evaluate_fields(texts, TITLE_TRUTH[number])
                    page_results.append({
                        "physical_page": number,
                        "dpi": dpi,
                        "rotation": rotation,
                        "image_path": str(image_path),
                        "texts": texts,
                        "fields": fields,
                        "correct_field_count": sum(fields.values()),
                        "ocr_elapsed": elapsed,
                        "wall_time_ms": round((time.monotonic() - started) * 1000, 3),
                    })
            all_results.append({"physical_page": number, "truth": TITLE_TRUTH[number], "variants": page_results})
            write_json(output / f"p{number:03d}-results.json", page_results)
    best = []
    for page in all_results:
        winner = max(page["variants"], key=lambda item: (item["correct_field_count"], -item["wall_time_ms"]))
        best.append({"physical_page": page["physical_page"], "truth": page["truth"], "best": winner})
    summary = {"experiment": "title-region-dpi-rotation", "scope": "practice_only", "pages": list(pages), "dpis": dpis, "rotations": rotations, "best_by_page": best}
    write_json(output / "title-region-results.json", all_results)
    write_json(output / "title-region-summary.json", summary)
    return summary


def add_title_region_parser(subparsers) -> None:
    parser = subparsers.add_parser("title-region", help="compare title-region OCR by DPI and rotation on practice pages")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--pages")
    parser.add_argument("--dpis", default="150,288")
    parser.add_argument("--rotations", default="0,90,270")
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(run_title_region_experiment(args), ensure_ascii=False, indent=2)))
