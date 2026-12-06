from __future__ import annotations

import argparse
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import pymupdf

from . import SCHEMA_VERSION, __version__
from .config import PAGE_SETS, ROUTE_IDS, SOURCE_SHA256
from .io import sha256_file, write_json


def parse_pages(value: str | None, mode: str) -> tuple[int, ...]:
    allowed = PAGE_SETS[mode]
    if not value:
        return allowed
    requested = tuple(sorted({int(part.strip()) for part in value.split(",") if part.strip()}))
    invalid = sorted(set(requested) - set(allowed))
    if invalid:
        raise ValueError(f"pages {invalid} are not registered for {mode}: {list(allowed)}")
    return requested


def page_geometry(page: pymupdf.Page, dpi: int) -> dict:
    media = page.mediabox
    crop = page.cropbox
    return {
        "media_box": [media.x0, media.y0, media.x1, media.y1],
        "crop_box": [crop.x0, crop.y0, crop.x1, crop.y1],
        "rotation": page.rotation,
        "render_dpi": dpi,
        "render_transform": {
            "kind": "pymupdf_pixmap_then_derotate",
            "scale": dpi / 72.0,
            "page_rotation": page.rotation,
        },
        "page_size_pt": [crop.width, crop.height],
        "origin_box": "cropbox",
        "coordinate_space": "pdf_pt_bl",
    }


def create_manifest(args: argparse.Namespace) -> Path:
    source = Path(args.pdf).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    actual_hash = sha256_file(source)
    if args.mode in {"practice", "locked", "boundary"} and actual_hash != SOURCE_SHA256:
        raise ValueError("source SHA-256 does not match the frozen public strong-current PDF")
    if args.round < 1:
        raise ValueError("round must be a positive integer")
    pages = parse_pages(args.pages, args.mode)
    run_dir = Path(args.output_root).resolve() / args.run_id / f"round-{args.round}"
    run_dir.mkdir(parents=True, exist_ok=False)
    with pymupdf.open(source) as document:
        page_records = []
        for number in pages:
            page = document[number - 1]
            geometry = page_geometry(page, args.dpi)
            page_records.append({
                "page_id": f"strong-current:p{number:03d}",
                "physical_page": number,
                "role": args.mode,
                "status": "planned",
                "geometry": geometry,
                "route_ids": list(ROUTE_IDS),
            })
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "prototype_version": __version__,
        "run_id": args.run_id,
        "round_id": args.round,
        "mode": args.mode,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "source_ref": source.name,
            "source_path": str(source),
            "sha256": actual_hash,
            "bytes": source.stat().st_size,
        },
        "pages": page_records,
        "routes": [
            {"route_id": route_id, "status": "planned", "pages": list(pages)}
            for route_id in ROUTE_IDS
        ],
        "components": {
            "python": platform.python_version(),
            "pymupdf": pymupdf.__version__,
        },
        "render_dpi": args.dpi,
        "instructions": {
            "name": "frozen-public-page-observation-v1",
            "answer_access": "forbidden",
            "repository_access_for_reading_model": "forbidden",
        },
    }
    target = run_dir / "input-manifest.json"
    write_json(target, manifest)
    (run_dir / "pages").mkdir(exist_ok=True)
    (run_dir / "observations").mkdir(exist_ok=True)
    (run_dir / "exports").mkdir(exist_ok=True)
    return run_dir


def add_prepare_parser(subparsers) -> None:
    parser = subparsers.add_parser("prepare", help="freeze input manifest and page geometry")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--mode", choices=sorted(PAGE_SETS), required=True)
    parser.add_argument("--pages", help=f"comma-separated subset of the registered {PAGE_SETS.keys()} pages")
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--output-root", default="/tmp/opencode/aidc-prototype-runs")
    parser.set_defaults(handler=lambda args: print(create_manifest(args)))
