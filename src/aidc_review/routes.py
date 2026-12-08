from __future__ import annotations

import base64
import importlib.metadata
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse, urlunparse

import pymupdf
import requests
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

from .config import RUNNABLE_MODES, DEFAULT_GLM_API_BASE, DEFAULT_MODEL, ROUTE_IDS
from .io import append_jsonl, read_json, sha256_file, write_json
from .rendering import image_evidence, native_evidence, render_page


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def observation(route: str, page: dict, index: int, kind: str, text: str, evidence: dict, extra: dict | None = None) -> dict:
    value = {
        "observation_id": f"obs-{route}-p{page['physical_page']:03d}-{index:06d}",
        "route_id": route,
        "page_id": page["page_id"],
        "physical_page": page["physical_page"],
        "kind": kind,
        "raw": {"text": text},
        "evidence": evidence,
        "producer": extra or {},
        "immutability": "append_only",
    }
    return value


def page_result(route: str, page: dict, status: str, observations: list[dict], started: float, **extra) -> dict:
    elapsed = time.monotonic() - started
    return {
        "route_id": route,
        "page_id": page["page_id"],
        "physical_page": page["physical_page"],
        "status": status,
        "observation_count": len(observations),
        "observations": observations,
        "started_at": epoch_iso(time.time() - elapsed),
        "wall_time_ms": round(elapsed * 1000, 3),
        **extra,
    }


def epoch_iso(value: float) -> str:
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def save_page_result(run_dir: Path, result: dict) -> None:
    route = result["route_id"]
    number = result["physical_page"]
    write_json(run_dir / "observations" / route / f"p{number:03d}.json", result)
    append_jsonl(run_dir / f"observations-{route}.jsonl", result)


def native_worker(run_dir: Path, source: Path, pages: list[dict], dpi: int) -> dict:
    results = []
    for page in pages:
        started = time.monotonic()
        number = page["physical_page"]
        try:
            with pymupdf.open(source) as document:
                pdf_page = document[number - 1]
                words = pdf_page.get_text("words", sort=False)
                observations = [
                    observation("native", page, index + 1, "pdf_text", str(word[4]), native_evidence(pdf_page, list(word[:4])), {
                        "component": "pymupdf",
                        "version": pymupdf.__version__,
                        "source_locator": {"block": word[5], "line": word[6], "word": word[7]},
                    })
                    for index, word in enumerate(words)
                ]
                summary = {
                    "native_text_words": len(words),
                    "vector_paths": len(pdf_page.get_cdrawings()),
                    "embedded_image_records": len(pdf_page.get_images(full=True)),
                }
                observations.append(observation("native", page, len(observations) + 1, "native_page_summary", json.dumps(summary, ensure_ascii=False), {
                    "space": "pdf_pt_bl", "bbox": [0, 0, pdf_page.cropbox.width, pdf_page.cropbox.height],
                    "coordinate_source": "native", "origin_box": "cropbox", "transform_id": "page-bounds-v1",
                }, {"component": "pymupdf", "version": pymupdf.__version__}))
                result = page_result("native", page, "completed", observations, started, native_summary=summary)
        except Exception as exc:
            result = page_result("native", page, "failed", [], started, error={"type": type(exc).__name__, "message": str(exc)[:500]})
        save_page_result(run_dir, result)
        results.append(result)
    return summarize_route("native", results)


def ocr_worker(run_dir: Path, source: Path, pages: list[dict], dpi: int) -> dict:
    results = []
    try:
        engine = RapidOCR()
        engine_version = importlib.metadata.version("rapidocr_onnxruntime")
    except Exception as exc:
        for page in pages:
            started = time.monotonic()
            result = page_result("local_ocr", page, "failed", [], started, error={"type": type(exc).__name__, "message": str(exc)[:500]})
            save_page_result(run_dir, result)
            results.append(result)
        return summarize_route("local_ocr", results)
    for page in pages:
        started = time.monotonic()
        number = page["physical_page"]
        image_path = run_dir / "pages" / f"p{number:03d}.png"
        try:
            if not image_path.exists():
                render_page(source, number, dpi, image_path)
            with pymupdf.open(source) as document:
                pdf_page = document[number - 1]
                raw_result, elapsed = engine(str(image_path))
                observations = []
                for index, item in enumerate(raw_result or []):
                    box, text, score = item
                    xs = [float(point[0]) for point in box]
                    ys = [float(point[1]) for point in box]
                    evidence = image_evidence(pdf_page, [min(xs), min(ys), max(xs), max(ys)], dpi)
                    evidence["crop_artifact"] = {"ref": f"pages/p{number:03d}.png", "sha256": sha256_file(image_path)}
                    observations.append(observation("local_ocr", page, index + 1, "ocr_text", str(text), evidence, {
                        "component": "rapidocr_onnxruntime", "version": engine_version,
                        "confidence": {"value": float(score), "scale": "rapidocr_raw"},
                    }))
                result = page_result("local_ocr", page, "completed", observations, started, engine_elapsed=elapsed)
        except Exception as exc:
            result = page_result("local_ocr", page, "failed", [], started, error={"type": type(exc).__name__, "message": str(exc)[:500]})
        save_page_result(run_dir, result)
        results.append(result)
    return summarize_route("local_ocr", results)


def glm_key() -> str | None:
    for name in ("GLM_API_KEY", "ZHIPU_API_KEY", "BIGMODEL_API_KEY"):
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    return None


def glm_providers() -> list[dict]:
    raw = os.environ.get("GLM_CREDENTIALS_JSON")
    providers = []
    if raw:
        value = json.loads(raw)
        if not isinstance(value, list):
            raise ValueError("GLM_CREDENTIALS_JSON must be a list")
        for index, item in enumerate(value):
            key = item.get("api_key")
            if key:
                providers.append({"name": item.get("name", f"glm-provider-{index + 1}"), "key": key, "endpoint": normalize_endpoint(item.get("base_url") or DEFAULT_GLM_API_BASE)})
    else:
        key = glm_key()
        if key:
            providers.append({"name": "environment", "key": key, "endpoint": normalize_endpoint(os.environ.get("GLM_API_BASE", DEFAULT_GLM_API_BASE))})
    return providers


def normalize_endpoint(base: str) -> str:
    base = base.rstrip("/")
    parsed = urlparse(base)
    if parsed.hostname in {"open.bigmodel.cn", "www.open.bigmodel.cn"} and not parsed.path.endswith("/api/paas/v4/chat/completions"):
        base = urlunparse((parsed.scheme or "https", parsed.netloc, "/api/paas/v4", "", "", ""))
    return base if base.endswith("/chat/completions") else base + "/chat/completions"


def redact_credentials(message: str, providers: list[dict]) -> str:
    for provider in providers:
        message = message.replace(provider["key"], "[redacted]")
    return message[:500]


def extraction_instruction() -> dict:
    return {
        "name": "frozen-public-page-observation-v1",
        "schema": {"observations": [{"raw_text": "string", "kind": "text|equipment|table_cell|title_block|other", "bbox_norm": "[x0,y0,x1,y1] in displayed-image normalized coordinates or null", "confidence": "0..1 or null"}]},
        "rules": [
            "Use only the supplied public page image; no outside or repository knowledge.",
            "Transcribe visible sheet numbers, equipment tags, capacities and other relevant text without completing missing values.",
            "Do not infer totals, entity identity, review issues or compliance. Return an empty list when unreadable.",
            "Return JSON only; normalized coordinates refer to the displayed image before PDF conversion by the program.",
        ],
    }


def parse_model_json(content: str) -> dict:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.removeprefix("```json").removeprefix("```JSON").removeprefix("```").removesuffix("```").strip()
    value = json.loads(cleaned)
    if not isinstance(value, dict) or not isinstance(value.get("observations"), list):
        raise ValueError("multimodal response must contain an observations list")
    return value


def multimodal_worker(run_dir: Path, source: Path, pages: list[dict], dpi: int) -> dict:
    results = []
    providers = glm_providers()
    model = os.environ.get("GLM_MODEL", DEFAULT_MODEL)
    instruction = extraction_instruction()
    write_json(run_dir / "frozen-extraction-instructions.json", instruction)
    if not providers:
        for page in pages:
            started = time.monotonic()
            result = page_result("multimodal", page, "blocked", [], started, error={"code": "missing_api_key", "message": "No GLM provider credentials were injected; no request was sent.", "request_sent": False}, model=model)
            save_page_result(run_dir, result)
            results.append(result)
        return summarize_route("multimodal", results)
    for page in pages:
        started = time.monotonic()
        number = page["physical_page"]
        image_path = run_dir / "pages" / f"p{number:03d}.png"
        attempts = []
        try:
            image_info = read_json(run_dir / "pages" / f"p{number:03d}-image.json")
            model_image_path = run_dir / "pages" / f"p{number:03d}-glm.jpg"
            with Image.open(image_path) as image:
                image.thumbnail((2560, 2560))
                image.convert("RGB").save(model_image_path, quality=90)
            encoded = base64.b64encode(model_image_path.read_bytes()).decode("ascii")
            success = None
            for provider in providers:
                payload = {
                    "model": model,
                    "temperature": 0,
                    "messages": [{"role": "user", "content": [
                        {"type": "text", "text": json.dumps(instruction, ensure_ascii=False)},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
                    ]}],
                }
                try:
                    response = requests.post(provider["endpoint"], headers={"Authorization": f"Bearer {provider['key']}", "Content-Type": "application/json"}, json=payload, timeout=180)
                    if response.status_code >= 400:
                        detail = redact_credentials(response.text[:300], providers)
                        attempts.append({"provider": provider["name"], "status": response.status_code, "error": detail})
                        retryable = response.status_code in {401, 403, 404, 408, 409, 425, 429, 500, 502, 503, 504} or any(word in detail.lower() for word in ("quota", "额度", "余额", "insufficient", "connection"))
                        if retryable:
                            continue
                        raise RuntimeError(f"GLM HTTP {response.status_code}: {detail}")
                    success = (provider, response)
                    attempts.append({"provider": provider["name"], "status": response.status_code})
                    break
                except (requests.ConnectionError, requests.Timeout) as exc:
                    attempts.append({"provider": provider["name"], "status": "connection_error", "error": redact_credentials(str(exc), providers)})
                    continue
            if success is None:
                result = page_result("multimodal", page, "failed", [], started, error={"code": "all_glm_providers_failed", "request_sent": bool(attempts)}, attempts=attempts, model=model)
                save_page_result(run_dir, result)
                results.append(result)
                continue
            provider, response = success
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(str(part.get("text", "")) if isinstance(part, dict) else str(part) for part in content)
            parsed = parse_model_json(content)
            with pymupdf.open(source) as document:
                pdf_page = document[number - 1]
                observations = []
                for index, item in enumerate(parsed["observations"]):
                    norm = item.get("bbox_norm")
                    if isinstance(norm, list) and len(norm) == 4 and all(isinstance(x, (int, float)) for x in norm):
                        pixels = [norm[0] * image_info["width"], norm[1] * image_info["height"], norm[2] * image_info["width"], norm[3] * image_info["height"]]
                        evidence = image_evidence(pdf_page, pixels, dpi)
                    else:
                        evidence = {"space": "pdf_pt_bl", "bbox": None, "coordinate_source": "render_estimated", "evidence_status": "missing"}
                    evidence["crop_artifact"] = {"ref": f"pages/p{number:03d}.png", "sha256": image_info["sha256"]}
                    observations.append(observation("multimodal", page, index + 1, str(item.get("kind") or "other"), str(item.get("raw_text") or ""), evidence, {
                        "component": model, "provider": provider["name"],
                        "confidence": {"value": item.get("confidence"), "scale": "model_self_reported"},
                    }))
                write_json(run_dir / "observations" / "multimodal" / f"p{number:03d}-raw.json", {"model": model, "provider": provider["name"], "content": content, "usage": body.get("usage")})
                result = page_result("multimodal", page, "completed", observations, started, model=model, provider=provider["name"], request_sent=True, attempts=attempts)
        except Exception as exc:
            message = redact_credentials(str(exc), providers)
            result = page_result("multimodal", page, "failed", [], started, error={"type": type(exc).__name__, "message": message, "request_sent": bool(attempts)}, attempts=attempts, model=model)
        save_page_result(run_dir, result)
        results.append(result)
    return summarize_route("multimodal", results)


def summarize_route(route: str, results: list[dict]) -> dict:
    return {
        "route_id": route,
        "page_count": len(results),
        "observation_count": sum(result["observation_count"] for result in results),
        "pages": [{"physical_page": result["physical_page"], "status": result["status"], "observation_count": result["observation_count"], "wall_time_ms": result["wall_time_ms"]} for result in results],
        "status": "completed" if all(result["status"] == "completed" for result in results) else "blocked" if all(result["status"] == "blocked" for result in results) else "partial",
        "wall_time_ms": round(sum(result["wall_time_ms"] for result in results), 3),
    }


def run_routes(run_dir_arg: str) -> dict:
    run_dir = Path(run_dir_arg).resolve()
    manifest = read_json(run_dir / "input-manifest.json")
    if manifest["mode"] not in RUNNABLE_MODES:
        raise RuntimeError("only registered practice or development pages may run in this implementation; locked evaluation and boundary answer runs are disabled")
    source = Path(manifest["source"]["source_path"])
    pages = manifest["pages"]
    dpi = manifest["render_dpi"]
    for page in pages:
        number = page["physical_page"]
        image_info = render_page(source, number, dpi, run_dir / "pages" / f"p{number:03d}.png")
        write_json(run_dir / "pages" / f"p{number:03d}-image.json", image_info)
    workers: dict[str, Callable[[], dict]] = {
        "native": lambda: native_worker(run_dir, source, pages, dpi),
        "local_ocr": lambda: ocr_worker(run_dir, source, pages, dpi),
        "multimodal": lambda: multimodal_worker(run_dir, source, pages, dpi),
    }
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {route: executor.submit(workers[route]) for route in ROUTE_IDS}
        routes = {}
        for route in ROUTE_IDS:
            try:
                routes[route] = futures[route].result()
            except Exception as exc:
                routes[route] = {"route_id": route, "status": "failed", "error": {"type": type(exc).__name__, "message": str(exc)[:500]}}
            write_json(run_dir / f"route-status-{route}.json", routes[route])
    summary = {"run_id": manifest["run_id"], "round_id": manifest["round_id"], "mode": manifest["mode"], "completed_at": utc_now(), "routes": routes}
    write_json(run_dir / "run-summary.json", summary)
    return summary


def add_run_parser(subparsers) -> None:
    parser = subparsers.add_parser("run", help="run native, local OCR and GLM in parallel on registered practice pages")
    parser.add_argument("--run-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(run_routes(args.run_dir), ensure_ascii=False, indent=2)))
