from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .artifacts import export_csv, validate_result
from .io import read_json, write_json, write_jsonl
from .system_region import SYSTEM_TRUTH
from .title_region import normalize_text


def stable_id(prefix: str, value: str) -> str:
    return prefix + "-" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def exact(items: list[dict], text: str) -> dict | None:
    return next((item for item in items if item.get("raw_text") == text), None)


def containing(items: list[dict], text: str) -> dict | None:
    return next((item for item in items if normalize_text(text) in normalize_text(str(item.get("raw_text", "")))), None)


def make_observation(observation_id: str, route: str, page_id: str, page: int, kind: str, text: str, evidence: dict, component: str) -> dict:
    return {
        "observation_id": observation_id,
        "route_id": route,
        "page_id": page_id,
        "physical_page": page,
        "kind": kind,
        "raw": {"text": text},
        "evidence": evidence,
        "evidence_ids": ["ev-" + observation_id] if evidence.get("bbox") else [],
        "producer": {"component": component, "source_round": 8},
        "immutability": "append_only",
    }


def validate_equipment_scope(items: list[dict]) -> None:
    expected = sorted(tag for truth in SYSTEM_TRUTH.values() for tag in truth["tags"])
    actual = sorted(item["tag"] for item in items)
    if actual != expected:
        raise ValueError(f"equipment scope mismatch: {actual} != {expected}")
    if any(item["status"] != "pending" or item["human_review"]["state"] != "pending" for item in items):
        raise ValueError("all equipment items must wait for human gates")


def integrate_equipment(base_run_arg: str, round8_arg: str, output_arg: str) -> dict:
    base_run = Path(base_run_arg).resolve()
    round8 = Path(round8_arg).resolve()
    output = Path(output_arg).resolve()
    output.mkdir(parents=True, exist_ok=False)
    result = read_json(base_run / "result.json")
    checks = read_json(base_run / "checks.json")
    observations = list(result["source_observations"])
    evidence_records = list(result["evidence"])
    entities = []
    items = []
    step_records = []
    for number, truth in SYSTEM_TRUTH.items():
        page_id = f"strong-current:p{number:03d}"
        fixed = read_json(round8 / f"p{number:03d}-dpi288-fixed-detail.json")
        for tag in truth["tags"]:
            side = "left" if tag == truth["tags"][0] else "right"
            block = read_json(round8 / f"p{number:03d}-{side}-candidate-block.json")
            ocr_tag = exact(block["ocr"]["observations"], tag)
            ocr_capacity = exact(block["ocr"]["observations"], truth["capacity"])
            fixed_tag = containing(fixed["observations"], tag)
            glm_tag = exact(block["glm"]["observations"], tag)
            if not all((ocr_tag, ocr_capacity, fixed_tag, glm_tag)):
                raise ValueError(f"round 8 validated observations missing for {tag}")
            primary = make_observation(stable_id("obs-equipment-ocr", tag), "local_ocr", page_id, number, "equipment_tag", tag, ocr_tag["evidence"], "round8_candidate_block_ocr_360")
            capacity = make_observation(stable_id("obs-equipment-capacity", tag), "local_ocr", page_id, number, "equipment_capacity", truth["capacity"], ocr_capacity["evidence"], "round8_candidate_block_ocr_360")
            fixed_observation = make_observation(stable_id("obs-equipment-fixed288", tag), "local_ocr", page_id, number, "equipment_tag", tag, fixed_tag["evidence"], "round8_fixed_detail_ocr_288")
            glm_observation = make_observation(stable_id("obs-equipment-glm", tag), "multimodal", page_id, number, "equipment_tag_candidate", tag, glm_tag["evidence"], "glm-5.3-flash-candidate-only")
            new_observations = [primary, capacity, fixed_observation, glm_observation]
            observations.extend(new_observations)
            for item in new_observations:
                if item["evidence"].get("bbox"):
                    evidence_records.append({"evidence_id": "ev-" + item["observation_id"], "observation_id": item["observation_id"], "page_id": page_id, "route_id": item["route_id"], **item["evidence"]})
            entity_id = stable_id("ent-equipment", tag)
            entity = {
                "entity_id": entity_id,
                "tag": tag,
                "name_raw": "transformer",
                "spec_raw": [truth["capacity"]],
                "capacity_candidates": [truth["capacity"]],
                "member_observation_ids": [item["observation_id"] for item in new_observations],
                "evidence_ids": [evidence for item in new_observations for evidence in item["evidence_ids"]],
                "page_ids": [page_id],
                "physical_pages": [number],
                "status": "candidate",
                "source_method": "round8-fixed-detail-288-and-candidate-block",
            }
            item = {
                "item_id": stable_id("item-equipment", tag),
                "entity_ids": [entity_id],
                "name_raw": "transformer",
                "tag": tag,
                "spec_raw": [truth["capacity"]],
                "quantity": {"value": 1, "unit": "台", "kind": "unique_tag_candidate"},
                "counting_scope": {"type": "unique_practice_tag", "physical_pages": [number]},
                "evidence_ids": entity["evidence_ids"],
                "status": "pending",
                "human_review": {"state": "pending"},
                "note": "仅限练习页和已读对标签；不是完整清单，人工门未通过。",
            }
            entities.append(entity)
            items.append(item)
            step_records.append({"physical_page": number, "tag": tag, "entity_id": entity_id, "item_id": item["item_id"], "ocr_evidence_valid": True, "glm_coordinate_valid": False, "status": "pending"})
    validate_equipment_scope(items)
    result["source_observations"] = observations
    result["evidence"] = evidence_records
    result["derived_entities"] = [*result.get("derived_entities", []), *entities]
    result["equipment_items"] = [*result.get("equipment_items", []), *items]
    result["run"]["round_id"] = 8
    result["run"]["integration"] = "round8_validated_equipment_candidates"
    result["run"]["read_run_performed"] = False
    result["coverage"]["equipment_label_scope"] = "practice pages 17/22; four exact tags only; not a complete equipment list"
    checks["equipment_items"] = result["equipment_items"]
    write_json(output / "input-manifest.json", {**read_json(base_run / "input-manifest.json"), "round_id": 8, "integration": "round8_equipment_only_no_read_run"})
    write_json(output / "checks.json", checks)
    write_jsonl(output / "entities.jsonl", entities)
    write_json(output / "equipment-step.json", {"scope": "practice_only_four_validated_tags", "items": step_records, "human_gates": "all_pending"})
    write_json(output / "gates.json", [{"gate_id": key, "name": name, "status": "pending"} for key, name in [("G1", "图包与图号索引"), ("G2", "实体归并与数量口径"), ("G3", "规则卡及适用性"), ("G4", "最终清单与导出")]])
    write_jsonl(output / "audit.jsonl", [])
    errors = validate_result(result)
    if errors:
        raise ValueError("invalid integrated result: " + "; ".join(errors))
    result_hash = write_json(output / "result.json", result)
    (output / "result.sha256").write_text(f"{result_hash}  result.json\n", encoding="utf-8")
    export_csv(output, result)
    return {"output_dir": str(output), "candidate_count": len(items), "entity_count": len(entities), "result_sha256": result_hash, "human_gates": "all_pending", "read_run_performed": False}


def add_equipment_integrate_parser(subparsers) -> None:
    parser = subparsers.add_parser("equipment-integrate", help="integrate the four validated round-8 labels without a new read run")
    parser.add_argument("--run-dir", required=True, help="base integrated practice result, e.g. round 7")
    parser.add_argument("--round8-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(integrate_equipment(args.run_dir, args.round8_dir, args.output_dir), ensure_ascii=False)))
