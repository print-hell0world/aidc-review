#!/usr/bin/env python3
"""Create a locked-run plan and whitelist only. Never renders pages or calls a model."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

EXPECTED_SHA256 = "280ed4aa9334295d3bc265481ce51b5a1d0ba4e44317412e9d931d4d0845a7a7"
PAGES = [2, 3, 4, 11, 16, 23, 24, 25, 26]


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-pdf", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--isolated-workdir", required=True)
    parser.add_argument("--round", type=int, required=True)
    parser.add_argument("--run-id", default="locked-acceptance")
    parser.add_argument("--write", action="store_true", help="write plan files after human review; default is dry-run")
    args = parser.parse_args()
    if args.round < 1:
        raise ValueError("round must be positive")
    source = Path(args.source_pdf).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    actual = digest(source)
    if actual != EXPECTED_SHA256:
        raise ValueError(f"unexpected source SHA-256: {actual}")
    output = Path(args.output_root).resolve()
    round_dir = output / args.run_id / f"round-{args.round}"
    manifest = {
        "schema_version": "aidc-locked-run-plan/0.1",
        "run_id": args.run_id,
        "round_id": args.round,
        "mode": "locked",
        "source": {"source_ref": source.name, "sha256": actual},
        "allowed_physical_pages": PAGES,
        "allowed_artifacts": ["page_images", "page_geometry", "frozen_extraction_instructions", "input_manifest"],
        "forbidden_artifacts": ["repository", "old_fact_file", "comparison_report", "model_or_ocr_output", "answer_crops", "historical_run_output", "other_engineer_labels"],
        "isolated_workdir": str(Path(args.isolated_workdir).resolve()),
        "round_dir": str(round_dir),
        "read_run_performed": False,
        "next_human_steps": ["review whitelist and hashes", "start a fresh isolated session", "obtain pre-run human signature", "only then execute reading"],
    }
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if args.write:
        round_dir.mkdir(parents=True, exist_ok=False)
        (round_dir / "input-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False) + "\n", encoding="utf-8")
        (round_dir / "input-whitelist.json").write_text(json.dumps({"allowed_physical_pages": PAGES, "forbidden_artifacts": manifest["forbidden_artifacts"]}, ensure_ascii=False) + "\n", encoding="utf-8")
        (round_dir / "session-plan.json").write_text(json.dumps({"session_id": None, "new_clean_session_required": True, "pre_run_signer": None, "post_run_signer": None}, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
