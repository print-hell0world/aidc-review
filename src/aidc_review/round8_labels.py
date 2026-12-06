from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pymupdf
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

from .io import read_json, write_json
from .rendering import pdf_bbox_to_image
from .system_region import SYSTEM_TRUTH, evaluate_system_texts, glm_system, ocr_system

DETAIL_RELATIVE_FULL = (0.150, 0.370, 0.385, 0.542)
KEYWORD = re.compile(r"kVA|MLVR|TR|UPS", re.I)


def crop_box_from_relative(width: int, height: int, relative=DETAIL_RELATIVE_FULL) -> tuple[int, int, int, int]:
    return (int(width * relative[0]), int(height * relative[1]), int(width * relative[2]), int(height * relative[3]))


def candidate_texts_from_existing(existing_dir: Path, page: int) -> list[dict]:
    candidates = []
    for dpi in (150, 288):
        path = existing_dir / f"p{page:03d}-dpi{dpi}-ocr.json"
        if not path.exists():
            continue
        result = read_json(path)
        for item in result.get("observations", []):
            if KEYWORD.search(item["raw_text"]):
                candidates.append({"dpi": dpi, "raw_text": item["raw_text"], "evidence": item["evidence"]})
    return candidates


def candidate_group_boxes(detail_result: dict, detail_box: tuple[int, int, int, int], page: pymupdf.Page, dpi: int) -> list[dict]:
    candidates = [item for item in detail_result["observations"] if KEYWORD.search(item["raw_text"])]
    width = detail_box[2] - detail_box[0]
    groups = {"left": [], "right": []}
    for item in candidates:
        bbox = item["evidence"].get("bbox")
        if not bbox:
            continue
        pixel = pdf_bbox_to_image(page, bbox, dpi)
        center = (pixel[0] + pixel[2]) / 2 - detail_box[0]
        groups["left" if center < width / 2 else "right"].append(pixel)
    blocks = []
    for name, boxes in groups.items():
        if not boxes:
            continue
        # Candidate positions determine the small block; padding captures nearby symbols without fixed target coordinates.
        x0 = max(detail_box[0], min(box[0] for box in boxes) - 180)
        y0 = max(detail_box[1], min(box[1] for box in boxes) - 180)
        x1 = min(detail_box[2], max(box[2] for box in boxes) + 180)
        y1 = min(detail_box[3], max(box[3] for box in boxes) + 180)
        blocks.append({"group": name, "crop_box": [x0, y0, x1, y1], "candidate_count": len(boxes)})
    return blocks


def run_round8(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    existing_dir = Path(args.existing_system_dir).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    engine = RapidOCR()
    all_results = []
    with pymupdf.open(source) as document:
        for number in (17, 22):
            truth = SYSTEM_TRUTH[number]
            page = document[number - 1]
            existing = candidate_texts_from_existing(existing_dir, number)
            methods = [{"cut_method": "existing_system_ocr_candidates", "candidate_count": len(existing), "candidates": existing, "evaluation": evaluate_system_texts([item["raw_text"] for item in existing], truth)}]
            fixed_results = []
            detail_result_360 = None
            detail_image_360 = None
            detail_box_360 = None
            for dpi in (150, 288, 360):
                pixmap = page.get_pixmap(dpi=dpi, alpha=False)
                full = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
                detail_box = crop_box_from_relative(full.width, full.height)
                detail = full.crop(detail_box)
                image_path = output / f"p{number:03d}-dpi{dpi}-fixed-detail.png"
                detail.save(image_path)
                result = ocr_system(engine, image_path, page, detail_box, dpi)
                result["cut_method"] = "fixed_equipment_detail"
                result["image_path"] = str(image_path)
                fixed_results.append(result)
                write_json(output / f"p{number:03d}-dpi{dpi}-fixed-detail.json", result)
                if dpi == 360:
                    detail_result_360 = result
                    detail_image_360 = detail
                    detail_box_360 = detail_box
            methods.extend(fixed_results)
            blocks = candidate_group_boxes(detail_result_360, detail_box_360, page, 360)
            if not blocks:
                methods.append({"cut_method": "ocr_candidate_grouped_blocks", "status": "no_candidates", "evaluation": evaluate_system_texts([], truth)})
            for block in blocks:
                block_box = tuple(int(v) for v in block["crop_box"])
                block_image = detail_image_360.crop((block_box[0] - detail_box_360[0], block_box[1] - detail_box_360[1], block_box[2] - detail_box_360[0], block_box[3] - detail_box_360[1]))
                image_path = output / f"p{number:03d}-{block['group']}-candidate-block.png"
                block_image.save(image_path)
                ocr = ocr_system(engine, image_path, page, block_box, 360)
                glm = glm_system(image_path, page, block_box, 360)
                combined_texts = [item["raw_text"] for item in ocr["observations"]] + [item["raw_text"] for item in glm.get("observations", [])]
                record = {"cut_method": "ocr_candidate_grouped_blocks", **block, "image_path": str(image_path), "ocr": ocr, "glm": glm, "combined_evaluation": evaluate_system_texts(combined_texts, truth)}
                write_json(output / f"p{number:03d}-{block['group']}-candidate-block.json", record)
                methods.append(record)
            page_result = {"physical_page": number, "truth": truth, "methods": methods}
            write_json(output / f"p{number:03d}-round8.json", page_result)
            all_results.append(page_result)
    summary = {"run": "round-8", "scope": "practice_pages_17_22_only", "cut_methods": sorted({method["cut_method"] for page in all_results for method in page["methods"]}), "pages": all_results, "stop_after_round": True}
    write_json(output / "round8-results.json", summary)
    return summary


def add_round8_parser(subparsers) -> None:
    parser = subparsers.add_parser("round8-labels", help="final candidate-guided equipment-label comparison on practice pages 17 and 22")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--existing-system-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(run_round8(args), ensure_ascii=False, indent=2)))
