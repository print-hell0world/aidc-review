from __future__ import annotations

import argparse
import base64
import json
import os
import time
from pathlib import Path

import pymupdf
import requests
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

from .config import DEFAULT_MODEL
from .io import write_json
from .rendering import image_evidence
from .routes import glm_providers, parse_model_json, redact_credentials
from .title_region import normalize_text

SYSTEM_TRUTH = {
    17: {"tags": ["MLVR303-3A-TR17", "MLVR304-3B-TR18"], "capacity": "3150kVA"},
    22: {"tags": ["MLVR315-13A-TR17", "MLVR316-13B-TR18"], "capacity": "3150kVA"},
}


def evaluate_system_texts(texts: list[str], truth: dict) -> dict:
    combined = normalize_text("".join(texts))
    correct = [tag for tag in truth["tags"] if normalize_text(tag) in combined]
    wrong = [text for text in texts if "MLVR" in text.upper() and normalize_text(text) not in {normalize_text(tag) for tag in correct}]
    return {
        "correct_tags": correct,
        "missed_tags": [tag for tag in truth["tags"] if tag not in correct],
        "capacity_seen": normalize_text(truth["capacity"]) in combined,
        "wrong_or_unverified_tag_candidates": wrong,
    }


def system_crop(image: Image.Image) -> tuple[Image.Image, tuple[int, int, int, int]]:
    w, h = image.size
    box = (int(.03 * w), int(.06 * h), int(.82 * w), int(.88 * h))
    return image.crop(box), box


def ocr_system(engine: RapidOCR, image_path: Path, page: pymupdf.Page, crop_box: tuple[int, int, int, int], dpi: int) -> dict:
    started = time.monotonic()
    raw, elapsed = engine(str(image_path))
    observations = []
    for index, item in enumerate(raw or []):
        box, text, score = item
        xs = [float(point[0]) + crop_box[0] for point in box]
        ys = [float(point[1]) + crop_box[1] for point in box]
        evidence = image_evidence(page, [min(xs), min(ys), max(xs), max(ys)], dpi)
        observations.append({"raw_text": str(text), "confidence": float(score), "evidence": evidence})
    texts = [item["raw_text"] for item in observations]
    return {"route_id": "local_ocr", "status": "completed", "observation_count": len(observations), "observations": observations, "evaluation": evaluate_system_texts(texts, SYSTEM_TRUTH[page.number + 1]), "wall_time_ms": round((time.monotonic() - started) * 1000, 3), "ocr_elapsed": elapsed}


def glm_system(image_path: Path, page: pymupdf.Page, crop_box: tuple[int, int, int, int], dpi: int) -> dict:
    started = time.monotonic()
    providers = glm_providers()
    model = os.environ.get("GLM_MODEL", DEFAULT_MODEL)
    if not providers:
        return {"route_id": "multimodal", "status": "blocked", "observation_count": 0, "observations": [], "error": "missing_injected_credentials"}
    instruction = {
        "task": "Transcribe only visible MLVR equipment tags and nearby kVA capacities from this public system-equipment crop.",
        "schema": {"observations": [{"raw_text": "visible text", "bbox_norm": "[x0,y0,x1,y1] normalized to this crop"}]},
        "rules": ["No outside/project memory", "No inferred tags or completion", "Every observation needs a normalized bbox", "Return JSON only"],
    }
    with Image.open(image_path) as image:
        image.thumbnail((3840, 3840))
        model_path = image_path.with_suffix(".glm.jpg")
        image.convert("RGB").save(model_path, quality=92)
        model_size = image.size
    encoded = base64.b64encode(model_path.read_bytes()).decode("ascii")
    attempts = []
    for provider in providers:
        try:
            response = requests.post(provider["endpoint"], headers={"Authorization": f"Bearer {provider['key']}"}, json={"model": model, "temperature": 0, "messages": [{"role": "user", "content": [{"type": "text", "text": json.dumps(instruction)}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}}]}]}, timeout=180)
            if response.status_code >= 400:
                detail = redact_credentials(response.text[:300], providers)
                attempts.append({"provider": provider["name"], "status": response.status_code, "error": detail})
                if response.status_code in {401, 403, 404, 408, 409, 425, 429, 500, 502, 503, 504} or any(word in detail.lower() for word in ("quota", "额度", "余额", "insufficient", "connection")):
                    continue
                raise RuntimeError(f"GLM HTTP {response.status_code}: {detail}")
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            parsed = parse_model_json(content)
            observations = []
            for item in parsed["observations"]:
                norm = item.get("bbox_norm")
                valid = isinstance(norm, list) and len(norm) == 4 and all(isinstance(x, (int, float)) for x in norm) and 0 <= norm[0] <= norm[2] <= 1 and 0 <= norm[1] <= norm[3] <= 1
                if valid:
                    x0 = crop_box[0] + norm[0] * (crop_box[2] - crop_box[0])
                    y0 = crop_box[1] + norm[1] * (crop_box[3] - crop_box[1])
                    x1 = crop_box[0] + norm[2] * (crop_box[2] - crop_box[0])
                    y1 = crop_box[1] + norm[3] * (crop_box[3] - crop_box[1])
                    evidence = image_evidence(page, [x0, y0, x1, y1], dpi)
                else:
                    evidence = {"space": "pdf_pt_bl", "bbox": None, "evidence_status": "missing_or_invalid"}
                observations.append({"raw_text": str(item.get("raw_text") or ""), "evidence": evidence})
            texts = [item["raw_text"] for item in observations]
            truth = SYSTEM_TRUTH.get(page.number + 1)
            evaluation = evaluate_system_texts(texts, truth) if truth else {
                "correct_tags": [],
                "missed_tags": [],
                "capacity_seen": False,
                "wrong_or_unverified_tag_candidates": [],
                "note": "no direct-truth mapping; candidate observations only",
            }
            return {"route_id": "multimodal", "status": "completed", "provider": provider["name"], "model": model, "model_input_size": model_size, "observation_count": len(observations), "observations": observations, "evaluation": evaluation, "attempts": attempts, "wall_time_ms": round((time.monotonic() - started) * 1000, 3)}
        except (requests.ConnectionError, requests.Timeout) as exc:
            attempts.append({"provider": provider["name"], "status": "connection_error", "error": redact_credentials(str(exc), providers)})
            continue
    return {"route_id": "multimodal", "status": "failed", "observation_count": 0, "observations": [], "attempts": attempts, "wall_time_ms": round((time.monotonic() - started) * 1000, 3)}


def run_system_region(args: argparse.Namespace) -> dict:
    source = Path(args.pdf).resolve()
    output = Path(args.output_dir).resolve()
    output.mkdir(parents=True, exist_ok=False)
    dpis = [int(x) for x in args.dpis.split(",")]
    engine = RapidOCR()
    all_results = []
    with pymupdf.open(source) as document:
        for number in (17, 22):
            page = document[number - 1]
            for dpi in dpis:
                pixmap = page.get_pixmap(dpi=dpi, alpha=False)
                full = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
                region, crop_box = system_crop(full)
                image_path = output / f"p{number:03d}-dpi{dpi}-system.png"
                region.save(image_path)
                ocr = ocr_system(engine, image_path, page, crop_box, dpi)
                write_json(output / f"p{number:03d}-dpi{dpi}-ocr.json", ocr)
                glm = glm_system(image_path, page, crop_box, dpi)
                write_json(output / f"p{number:03d}-dpi{dpi}-glm.json", glm)
                all_results.append({"physical_page": number, "dpi": dpi, "truth": SYSTEM_TRUTH[number], "ocr": ocr, "glm": glm})
    summary = {"experiment": "system-equipment-region", "scope": "practice_only", "results": all_results}
    write_json(output / "system-region-results.json", summary)
    return summary


def add_system_region_parser(subparsers) -> None:
    parser = subparsers.add_parser("system-region", help="compare OCR and GLM candidates on system-equipment regions")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--dpis", default="150,288")
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(run_system_region(args), ensure_ascii=False, indent=2)))
