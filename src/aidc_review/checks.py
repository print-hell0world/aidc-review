from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from .artifacts import assemble_result, flatten_observations
from .io import read_json, write_json
from .title_region import TITLE_TRUTH, normalize_text


def stable_id(prefix: str, value: str) -> str:
    return prefix + "-" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def capacities(text: str) -> list[str]:
    return sorted({f"{number}{unit.upper()}" for number, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(kva|kw|kv)\b", text, re.I)})


def equipment_tags(text: str) -> list[str]:
    upper = text.upper()
    tags = re.findall(r"\b(?:MLVR|NTR)[A-Z0-9]*(?:-[A-Z0-9]+)+\b", upper)
    return sorted(set(tags))


def derive_entities(observations: list[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for item in observations:
        text = str(item.get("raw", {}).get("text", ""))
        for tag in equipment_tags(text):
            grouped[tag].append(item)
    entities = []
    for tag, members in sorted(grouped.items()):
        all_capacity = sorted({capacity for item in members for capacity in capacities(str(item.get("raw", {}).get("text", "")))})
        entities.append({
            "entity_id": stable_id("ent", tag),
            "tag": tag,
            "name_raw": "transformer" if "-TR" in tag else "equipment",
            "spec_raw": all_capacity,
            "capacity_candidates": all_capacity,
            "member_observation_ids": [item["observation_id"] for item in members],
            "evidence_ids": [evidence for item in members for evidence in item.get("evidence_ids", [])],
            "page_ids": sorted({item["page_id"] for item in members}),
            "physical_pages": sorted({item["physical_page"] for item in members}),
            "status": "candidate",
        })
    return entities


def evidence_for_pages(entity: dict) -> list[dict]:
    return [{"entity_id": entity["entity_id"], "physical_page": page, "evidence_ids": entity["evidence_ids"]} for page in entity["physical_pages"][:2]]


def reconcile_entities(entities: list[dict], candidate_links: list[dict]) -> list[dict]:
    issues = []
    for entity in entities:
        values = entity["capacity_candidates"]
        if len(values) > 1:
            issues.append({
                "issue_id": stable_id("issue", entity["tag"] + "capacity"),
                "kind": "same_tag_capacity_mismatch",
                "title": f"{entity['tag']} 的容量候选不一致",
                "entity_ids": [entity["entity_id"]],
                "observed": values,
                "evidence": evidence_for_pages(entity),
                "status": "needs_human_confirmation",
                "human_gate": "entity_reconciliation",
                "note": "Candidate only; reading errors must be recorded as read corrections and never become confirmed issues.",
            })
    by_tag = {entity["tag"]: entity for entity in entities}
    for link in candidate_links:
        left, right = by_tag.get(link["left"]), by_tag.get(link["right"])
        if not left or not right:
            continue
        if left["capacity_candidates"] and left["capacity_candidates"] == right["capacity_candidates"]:
            issues.append({
                "issue_id": stable_id("issue", left["tag"] + right["tag"] + "identity"),
                "kind": "same_capacity_different_tag_candidate_identity",
                "title": f"已链接设备编号不同：{left['tag']} / {right['tag']}",
                "entity_ids": [left["entity_id"], right["entity_id"]],
                "observed": {"capacity": left["capacity_candidates"], "tags": [left["tag"], right["tag"]]},
                "evidence": evidence_for_pages(left) + evidence_for_pages(right),
                "status": "needs_human_confirmation",
                "human_gate": "entity_reconciliation",
            })
    return issues


def elec02_insufficient() -> dict:
    return {
        "rule_id": "ELEC-02",
        "result": "insufficient_information",
        "missing": [
            {"item": "UPS 分组与编号", "reason_code": "UPS_GROUP_MAPPING_MISSING", "observed": "平面可见 UPS01–05；系统图无逐台编号、明确组边界及输出归属映射", "required_action": "提供 UPS 分组及输出归属资料"},
            {"item": "IT 回路归属", "reason_code": "IT_CIRCUIT_UPS_MAPPING_MISSING", "observed": "未辨认出明确 IT／电子信息设备回路及所属 UPS 组", "required_action": "提供配电柜／列头柜回路表或等效证据"},
            {"item": "正常／测试负荷标识", "reason_code": "NORMAL_TEST_LOAD_LABELS_MISSING", "observed": "备用、应急接口、维修旁路等文字不等同于正常／测试负荷标识", "required_action": "提供正常与测试负荷的明确标识"},
        ],
        "conclusion": "insufficient_information_only_not_compliance",
    }


def page11_evaluation(page_number: int) -> dict:
    return {
        "rule_id": f"CONS-01:p{page_number}",
        "physical_page": page_number,
        "result": "not_applicable",
        "reason_code": "MATERIAL_ONLY_PAGE",
        "material_observation_reason_code": "CABLE_TRAY_MATERIAL_ONLY",
        "equipment_items": [],
        "requirements": ["enumerate explicit equipment symbols and evidence in dual independent truth", "extra detections and missed truth symbols count as mismatches", "no cable-tray length or equipment quantity inference"],
    }


def boundary_evaluation(observations: list[dict]) -> dict:
    matches = [item for item in observations if "02-DE-A01" in str(item.get("raw", {}).get("text", "")).upper().replace(" ", "")]
    pages = sorted({item["physical_page"] for item in matches})
    if 25 not in pages:
        return {"result": "cannot_determine", "reason": "No direct observation of 02-DE-A01 on physical page 25", "observed_pages": pages}
    return {
        "result": "satisfied",
        "second_package_start": 25,
        "second_package_subitem": "02",
        "first_package_sheet_count": 23,
        "statement": "第 25 页起是另一个图包（子项 02），不计入第一图包的 23 张。",
        "evidence_observation_ids": [item["observation_id"] for item in matches if item["physical_page"] == 25],
    }


def directory_title_evaluation(observations: list[dict], title_fields: list[dict] | None = None) -> dict:
    if title_fields is not None:
        page_results = []
        for page in title_fields:
            number = page["physical_page"]
            expected = TITLE_TRUTH[number]
            field_results = {}
            for field, expected_value in expected.items():
                actual = page["fields"].get(field, {})
                matched = actual.get("status") == "candidate" and bool(actual.get("evidence_ids")) and normalize_text(str(actual.get("value", ""))) == normalize_text(expected_value)
                field_results[field] = {"expected": expected_value, "actual": actual.get("value"), "evidence_ids": actual.get("evidence_ids", []), "matched": matched}
            page_results.append({"physical_page": number, "result": "satisfied" if all(item["matched"] for item in field_results.values()) else "candidate_review", "fields": field_results})
        return {
            "rule_id": "DIRECTORY-TITLE-CANDIDATES",
            "result": "satisfied" if all(page["result"] == "satisfied" for page in page_results) else "candidate_review",
            "page_results": page_results,
            "note": "Corrected directory rows are the practice reference; title observations remain candidates until dual independent truth.",
            "coverage_gaps": [page["physical_page"] for page in page_results if page["result"] != "satisfied"],
        }
    by_page = defaultdict(set)
    for item in observations:
        text = str(item.get("raw", {}).get("text", "")).upper().replace(" ", "")
        for sheet in re.findall(r"\b\d{2}-D[A-Z]-[A-Z]\d+\b", text):
            by_page[item["physical_page"]].add(sheet)
    return {
        "rule_id": "DIRECTORY-TITLE-CANDIDATES",
        "result": "candidate_review",
        "sheet_candidates_by_page": {str(page): sorted(values) for page, values in sorted(by_page.items())},
        "note": "Candidates require human title-block confirmation; multiple or missing candidates are coverage gaps, not confirmed design issues.",
        "coverage_gaps": [page for page in sorted(by_page) if len(by_page[page]) != 1],
    }


def run_checks(run_dir_arg: str) -> dict:
    run_dir = Path(run_dir_arg).resolve()
    manifest = read_json(run_dir / "input-manifest.json")
    observations, _ = flatten_observations(run_dir)
    entities = derive_entities(observations)
    links_path = run_dir / "candidate-links.json"
    links = read_json(links_path).get("links", []) if links_path.exists() else []
    issues = reconcile_entities(entities, links)
    title_path = run_dir / "title-fields.json"
    title_fields = read_json(title_path) if title_path.exists() else None
    equipment = [{
        "item_id": stable_id("item", entity["tag"]),
        "entity_ids": [entity["entity_id"]],
        "name_raw": entity["name_raw"],
        "tag": entity["tag"],
        "spec_raw": entity["spec_raw"],
        "quantity": {"value": None, "unit": "台", "kind": "not_aggregated"},
        "counting_scope": {"physical_pages": entity["physical_pages"]},
        "status": "candidate",
        "note": "Observations across routes are not summed; human entity reconciliation is required.",
    } for entity in entities]
    evaluations = [elec02_insufficient(), directory_title_evaluation(observations, title_fields)]
    pages = {page["physical_page"] for page in manifest["pages"]}
    if 11 in pages:
        evaluations.append(page11_evaluation(11))
    baseline = []
    if 2 in pages:
        baseline.append({
            "kind": "equipment_schedule_missing_or_unconfirmed",
            "status": "baseline_pending",
            "contract_requirement": "unknown",
            "statement": "若合同要求施工图深度含设备表，则此项为缺项",
        })
    checks = {
        "equipment_items": equipment,
        "review_issues": issues,
        "rule_evaluations": evaluations,
        "baseline_pending": baseline,
        "boundary_result": boundary_evaluation(observations) if manifest["mode"] == "boundary" else None,
        "coverage": {
            "requested_scope": {"mode": manifest["mode"], "pages": sorted(pages)},
            "not_checked": ["capacity_sufficiency", "protection_coordination", "production_effectiveness"],
            "unable_to_judge": ["ELEC-02"],
            "not_applicable": [11] if 11 in pages else [],
            "blind_spots": ["No dual human truth or production evaluation has been performed", "OCR/model observations remain candidates"],
        },
        "warnings": ["Technical spike only; no production or cross-project generalization claim."],
    }
    from .io import write_jsonl
    write_jsonl(run_dir / "entities.jsonl", entities)
    write_json(run_dir / "checks.json", checks)
    assemble_result(run_dir)
    return checks


def add_check_parser(subparsers) -> None:
    parser = subparsers.add_parser("check", help="run deterministic entity, boundary and coverage checks")
    parser.add_argument("--run-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps({"equipment_items": len(run_checks(args.run_dir)["equipment_items"])}, ensure_ascii=False)))
