from __future__ import annotations

import csv
import json
import os
from pathlib import Path

from . import SCHEMA_VERSION, __version__
from .config import ROUTE_IDS
from .io import read_json, read_jsonl, write_json


def flatten_observations(run_dir: Path) -> tuple[list[dict], list[dict]]:
    observations = []
    evidence = []
    manifest = read_json(run_dir / "input-manifest.json")
    sources = [(route, run_dir / f"observations-{route}.jsonl") for route in ROUTE_IDS]
    title_path = run_dir / "observations-title-region.jsonl"
    if title_path.exists():
        sources.append(("local_ocr", title_path))
    for route, path in sources:
        for page_result in read_jsonl(path):
            for item in page_result.get("observations", []):
                evidence_id = "ev-" + item["observation_id"]
                stored = {
                    **item,
                    "evidence_ids": [evidence_id] if item.get("evidence", {}).get("bbox") else [],
                    "run_id": manifest["run_id"],
                    "round_id": manifest["round_id"],
                }
                observations.append(stored)
                evidence.append({
                    "evidence_id": evidence_id,
                    "observation_id": item["observation_id"],
                    "page_id": item["page_id"],
                    "route_id": route,
                    **item["evidence"],
                })
    return observations, evidence


def validate_result(result: dict) -> list[str]:
    errors = []
    observation_ids = [item["observation_id"] for item in result["source_observations"]]
    evidence_ids = [item["evidence_id"] for item in result["evidence"]]
    entity_ids = {item["entity_id"] for item in result["derived_entities"]}
    if len(observation_ids) != len(set(observation_ids)):
        errors.append("duplicate observation_id")
    if len(evidence_ids) != len(set(evidence_ids)):
        errors.append("duplicate evidence_id")
    known_observations = set(observation_ids)
    for item in result["source_observations"]:
        if item["route_id"] not in ROUTE_IDS:
            errors.append(f"unknown route_id: {item['route_id']}")
        for reference in item.get("evidence_ids", []):
            if reference not in set(evidence_ids):
                errors.append(f"missing evidence reference: {reference}")
    for item in result["evidence"]:
        if item.get("space") != "pdf_pt_bl":
            errors.append(f"invalid coordinate space on {item['evidence_id']}")
        bbox = item.get("bbox")
        if bbox is not None and (len(bbox) != 4 or not all(isinstance(v, (int, float)) for v in bbox) or bbox[0] > bbox[2] or bbox[1] > bbox[3]):
            errors.append(f"invalid bbox on {item['evidence_id']}")
    for entity in result["derived_entities"]:
        for reference in entity.get("member_observation_ids", []):
            if reference not in known_observations:
                errors.append(f"missing member observation: {reference}")
    for output in [*result["equipment_items"], *result["review_issues"]]:
        for reference in output.get("entity_ids", []):
            if reference not in entity_ids:
                errors.append(f"missing output entity: {reference}")
    if set(result.get("routes", {})) != set(ROUTE_IDS):
        errors.append("all three route statuses must be present, including blocked or failed routes")
    return errors


def assemble_result(run_dir_arg: str) -> dict:
    run_dir = Path(run_dir_arg).resolve()
    manifest = read_json(run_dir / "input-manifest.json")
    observations, evidence = flatten_observations(run_dir)
    entities = read_jsonl(run_dir / "entities.jsonl")
    checks = read_json(run_dir / "checks.json") if (run_dir / "checks.json").exists() else {}
    route_summaries = {route: read_json(run_dir / f"route-status-{route}.json") for route in ROUTE_IDS}
    coverage = checks.get("coverage") or {
        "requested_scope": {"mode": manifest["mode"], "pages": [page["physical_page"] for page in manifest["pages"]]},
        "route_coverage": [
            {"route_id": route, "physical_page": page["physical_page"], "status": page["status"]}
            for route in ROUTE_IDS for page in route_summaries[route].get("pages", [])
        ],
        "not_checked": [],
        "unable_to_judge": [],
        "blind_spots": ["No human truth or production evaluation has been performed."],
    }
    result = {
        "schema_version": SCHEMA_VERSION,
        "run": {
            "run_id": manifest["run_id"], "round_id": manifest["round_id"], "mode": manifest["mode"],
            "prototype_version": __version__, "code_revision": os.environ.get("AIDC_CODE_REVISION", "unrecorded-worktree"),
            "canonicalization": "json-sort-keys-compact-utf8-v1", "hash_algorithm": "sha256",
        },
        "documents": [manifest["source"]],
        "pages": manifest["pages"],
        "evidence": evidence,
        "source_observations": observations,
        "derived_entities": entities,
        "title_fields": read_json(run_dir / "title-fields.json") if (run_dir / "title-fields.json").exists() else [],
        "equipment_items": checks.get("equipment_items", []),
        "review_issues": checks.get("review_issues", []),
        "rule_evaluations": checks.get("rule_evaluations", []),
        "baseline_pending": checks.get("baseline_pending", []),
        "boundary_result": checks.get("boundary_result"),
        "coverage": coverage,
        "human_review": read_jsonl(run_dir / "audit.jsonl"),
        "routes": route_summaries,
        "warnings": checks.get("warnings", []),
        "telemetry": {"route_wall_time_ms": {route: route_summaries[route].get("wall_time_ms") for route in ROUTE_IDS}, "cost_kind": "measured_wall_time_only"},
    }
    errors = validate_result(result)
    if errors:
        raise ValueError("invalid result: " + "; ".join(errors))
    result_hash = write_json(run_dir / "result.json", result)
    (run_dir / "result.sha256").write_text(f"{result_hash}  result.json\n", encoding="utf-8")
    export_csv(run_dir, result)
    return result


def export_csv(run_dir: Path, result: dict) -> None:
    target = run_dir / "exports" / "equipment-items.csv"
    target.parent.mkdir(exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["run_id", "round_id", "result_sha256", "item_id", "entity_ids", "name_raw", "tag", "spec_raw", "quantity", "unit", "status"])
        result_hash = (run_dir / "result.sha256").read_text(encoding="utf-8").split()[0]
        for item in result["equipment_items"]:
            quantity = item.get("quantity") or {}
            writer.writerow([result["run"]["run_id"], result["run"]["round_id"], result_hash, item.get("item_id"), ";".join(item.get("entity_ids", [])), item.get("name_raw"), item.get("tag"), item.get("spec_raw"), quantity.get("value"), quantity.get("unit"), item.get("status")])


def add_assemble_parser(subparsers) -> None:
    parser = subparsers.add_parser("assemble", help="assemble and validate the three-route layered result")
    parser.add_argument("--run-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps({"run_dir": args.run_dir, "observation_count": len(assemble_result(args.run_dir)["source_observations"])}, ensure_ascii=False)))
