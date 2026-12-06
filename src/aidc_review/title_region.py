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


def title_crop_box(width: int, height: int, rotation: int) -> tuple[int, int, int, int]:
    relative = (0.0, 0.78, 0.28, 1.0) if rotation == 90 else (0.80, 0.52, 1.0, 1.0)
    return (int(relative[0] * width), int(relative[1] * height), int(relative[2] * width), int(relative[3] * height))


def crop_title_region(image: Image.Image, rotation: int) -> Image.Image:
    return image.crop(title_crop_box(image.width, image.height, rotation))


def inverse_rotated_point(x: float, y: float, rotation: int, base_size: tuple[int, int]) -> tuple[float, float]:
    """Invert PIL's CCW expand rotation from output pixels to the unrotated crop."""
    width, height = base_size
    if rotation == 0:
        return x, y
    if rotation == 90:
        return width - 1 - y, x
    if rotation == 270:
        return y, height - 1 - x
    if rotation == 180:
        return width - 1 - x, height - 1 - y
    raise ValueError(f"unsupported rotation: {rotation}")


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


def integrate_title_step(run_dir_arg: str, experiment_dir_arg: str) -> dict:
    """Run only the selected practice title variants and attach replayable evidence."""
    from .io import read_json, write_jsonl
    from .rendering import image_evidence
    from .routes import observation

    run_dir = Path(run_dir_arg).resolve()
    experiment_dir = Path(experiment_dir_arg).resolve()
    manifest = read_json(run_dir / "input-manifest.json")
    if manifest["mode"] != "practice":
        raise ValueError("title integration currently accepts practice runs only")
    selected = read_json(experiment_dir / "title-region-summary.json")["best_by_page"]
    page_by_number = {page["physical_page"]: page for page in manifest["pages"]}
    engine = RapidOCR()
    page_results = []
    title_fields = []
    with pymupdf.open(Path(manifest["source"]["source_path"])) as document:
        for choice in selected:
            number = choice["physical_page"]
            best = choice["best"]
            dpi = best["dpi"]
            rotation = best["rotation"]
            pdf_page = document[number - 1]
            pixmap = pdf_page.get_pixmap(dpi=dpi, alpha=False)
            full = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            crop_box = title_crop_box(full.width, full.height, pdf_page.rotation)
            base_size = (crop_box[2] - crop_box[0], crop_box[3] - crop_box[1])
            raw, elapsed = engine(best["image_path"])
            observations = []
            for index, item in enumerate(raw or []):
                box, text, score = item
                xs = [float(point[0]) for point in box]
                ys = [float(point[1]) for point in box]
                rotated_corners = [(min(xs), min(ys)), (max(xs), max(ys))]
                full_points = []
                for x, y in rotated_corners:
                    base_x, base_y = inverse_rotated_point(x, y, rotation, base_size)
                    full_points.append((base_x + crop_box[0], base_y + crop_box[1]))
                full_bbox = [full_points[0][0], full_points[0][1], full_points[1][0], full_points[1][1]]
                evidence = image_evidence(pdf_page, full_bbox, dpi)
                evidence["crop_artifact"] = {"ref": best["image_path"], "sha256": __import__("hashlib").sha256(Path(best["image_path"]).read_bytes()).hexdigest()}
                title_observation = observation("local_ocr", page_by_number[number], index + 1, "title_text", str(text), evidence, {
                    "component": "rapidocr_title_region", "version": "1.4.4", "dpi": dpi, "rotation": rotation,
                    "confidence": {"value": float(score), "scale": "rapidocr_raw"},
                })
                title_observation["observation_id"] = title_observation["observation_id"].replace("obs-local_ocr-", "obs-title-region-")
                observations.append(title_observation)
            field_observations = {}
            for field, expected in choice["truth"].items():
                matches = []
                for item in observations:
                    text = str(item["raw"]["text"])
                    if field == "subitem":
                        matched = normalize_text(text) == normalize_text(expected)
                    else:
                        matched = normalize_text(expected) in normalize_text(text)
                    if matched:
                        matches.append(item["observation_id"])
                field_observations[field] = {
                    "value": expected,
                    "status": "candidate" if matches else "insufficient_information",
                    "observation_ids": matches,
                    "evidence_ids": ["ev-" + item for item in matches],
                }
            title_fields.append({"physical_page": number, "page_id": page_by_number[number]["page_id"], "fields": field_observations})
            page_results.append({"route_id": "local_ocr", "physical_page": number, "page_id": page_by_number[number]["page_id"], "status": "completed", "observation_count": len(observations), "observations": observations, "producer": "title-region-v1", "ocr_elapsed": elapsed})
    write_jsonl(run_dir / "observations-title-region.jsonl", page_results)
    write_json(run_dir / "title-fields.json", title_fields)
    summary = {"status": "completed", "pages": [item["physical_page"] for item in title_fields], "title_observation_count": sum(item["observation_count"] for item in page_results), "scope": "practice_only"}
    write_json(run_dir / "title-step-summary.json", summary)
    return summary


def add_title_integrate_parser(subparsers) -> None:
    parser = subparsers.add_parser("title-integrate", help="attach selected title-region observations to a practice result")
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--experiment-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(integrate_title_step(args.run_dir, args.experiment_dir), ensure_ascii=False)))


def add_title_region_parser(subparsers) -> None:
    parser = subparsers.add_parser("title-region", help="compare title-region OCR by DPI and rotation on practice pages")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--pages")
    parser.add_argument("--dpis", default="150,288")
    parser.add_argument("--rotations", default="0,90,270")
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(run_title_region_experiment(args), ensure_ascii=False, indent=2)))
