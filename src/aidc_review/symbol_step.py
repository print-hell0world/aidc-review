from __future__ import annotations

import argparse
import json
from pathlib import Path

from .artifacts import export_csv, validate_result
from .equipment_step import make_observation, stable_id
from .io import read_json, write_json, write_jsonl

GLYPH_MATCH_IOU = 0.3
GLYPH_NOTE = "图元候选（矢量形状特征＋渲染模板或相邻文字），未经人工确认；不是清单条目。"
# Which second route corroborates each named glyph: rendered template, or OCR text beside the mark.
CORROBORATION = {"ups": "template", "transformer": "template", "generator": "template", "breaker": "adjacent_text"}
DISPLAY_NAME = {"ups": "UPS", "transformer": "transformer", "generator": "generator", "breaker": "breaker"}


def _iou(a: list[float], b: list[float]) -> float:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if not inter:
        return 0.0
    area = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    return inter / (area(a) + area(b) - inter)


def match_glyphs(vector: list[dict], render: list[dict], iou_threshold: float = GLYPH_MATCH_IOU) -> list[list[dict]]:
    """Pair template matches to vector glyphs by overlap; unpaired items become single-member groups."""
    groups = [[item] for item in vector]
    used = set()
    for candidate in render:
        best, best_iou = None, 0.0
        for index, group in enumerate(groups):
            value = _iou(group[0]["evidence"]["bbox"], candidate["evidence"]["bbox"])
            if value > best_iou:
                best, best_iou = index, value
        if best is not None and best_iou >= iou_threshold:
            groups[best].append(candidate)
        else:
            groups.append([candidate])
    return groups


def glyph_observation(page_id: str, number: int, kind: str, component: str, evidence: dict, extra: dict) -> dict:
    key = json.dumps([number, kind, [round(value, 2) for value in evidence["bbox"]], extra], ensure_ascii=False, sort_keys=True)
    observation = make_observation(stable_id("obs-symbol", key), "native", page_id, number, kind, "", evidence, component)
    observation["raw"] = {"text": "", "device_candidate": kind.startswith("ups_glyph"), **extra}
    observation["producer"]["source_round"] = "symbols"
    return observation


def integrate_symbols(run_dir_arg: str, symbols_args: list[str], relations_arg: str, output_arg: str) -> dict:
    run_dir = Path(run_dir_arg).resolve()
    output = Path(output_arg).resolve()
    output.mkdir(parents=True, exist_ok=False)
    result = read_json(run_dir / "result.json")
    checks = read_json(run_dir / "checks.json") if (run_dir / "checks.json").exists() else {}
    manifest = read_json(run_dir / "input-manifest.json")
    page_ids = {page["physical_page"]: page["page_id"] for page in result["pages"]}
    observations = list(result["source_observations"])
    evidence_records = list(result["evidence"])
    entities = list(result.get("derived_entities", []))
    items = list(result.get("equipment_items", []))
    symbol_pages: set[int] = set()

    def add(observation: dict) -> None:
        observations.append(observation)
        if observation["evidence"].get("bbox"):
            evidence_records.append({"evidence_id": "ev-" + observation["observation_id"], "observation_id": observation["observation_id"], "page_id": observation["page_id"], "route_id": observation["route_id"], **observation["evidence"]})

    entity_counts: dict[str, int] = {}
    for symbols_arg in symbols_args:
        pages = read_json(Path(symbols_arg) / "symbol-results.json")
        for number_key, page_result in pages.items():
            number = int(number_key)
            symbol_pages.add(number)
            page_id = page_ids[number]
            candidates = page_result.get("candidates") or {"ups": {"vector": page_result.get("vector", []), "render": page_result.get("render", [])}}
            for kind, routes in candidates.items():
                if kind not in CORROBORATION:
                    continue
                vector = [glyph_observation(page_id, number, f"{kind}_glyph_candidate", f"vector_{kind}_v1", item["evidence"], {key: item[key] for key in ("inner_count", "in_group", "adjacent_texts", "corroborated_by_template") if key in item}) for item in routes.get("vector", [])]
                render = [glyph_observation(page_id, number, f"{kind}_glyph_template_match", "template_match_v1", item["evidence"], {"score": round(float(item["score"]), 4), "scale": item["scale"]}) for item in routes.get("render", [])]
                if CORROBORATION[kind] == "template":
                    groups = match_glyphs(vector, render)
                else:
                    groups = [[item] for item in vector]
                for group in groups:
                    anchor = group[0]
                    corroborated = (len(group) == 2) if CORROBORATION[kind] == "template" else bool(anchor["raw"].get("adjacent_texts"))
                    if not corroborated:
                        for item in group:
                            add(item)
                        continue
                    members = [item["observation_id"] for item in group]
                    evidence_ids = [evidence for item in group for evidence in item["evidence_ids"]]
                    entity_id = stable_id("ent-glyph", members[0])
                    name = DISPLAY_NAME[kind]
                    entities.append({
                        "entity_id": entity_id, "name_raw": name, "tag": "", "spec_raw": list(anchor["raw"].get("adjacent_texts", [])),
                        "member_observation_ids": members, "evidence_ids": evidence_ids,
                        "page_ids": [page_id], "physical_pages": [number], "status": "candidate",
                        "source_method": "+".join(item["producer"]["component"] for item in group) + ("+adjacent_ocr_text" if anchor["raw"].get("adjacent_texts") else ""),
                        "corroborated_by_both_routes": True,
                        "adjacent_texts": list(anchor["raw"].get("adjacent_texts", [])),
                    })
                    items.append({
                        "item_id": stable_id("item-glyph", members[0]), "entity_ids": [entity_id],
                        "name_raw": name, "tag": "", "spec_raw": list(anchor["raw"].get("adjacent_texts", [])),
                        "quantity": {"value": 1, "unit": "台", "kind": "glyph_candidate"},
                        "counting_scope": {"type": "glyph_candidate", "physical_pages": [number]},
                        "evidence_ids": evidence_ids, "status": "pending", "human_review": {"state": "pending"},
                        "corroborated_by_both_routes": True, "note": GLYPH_NOTE,
                    })
                    entity_counts[name] = entity_counts.get(name, 0) + 1
                    for item in group:
                        add(item)
            for cluster in page_result.get("clusters", []):
                if cluster["size_pt"][0] <= 30 and cluster["inner_count"] >= 4:
                    continue  # the UPS band is already carried as glyph candidates
                add(glyph_observation(page_id, number, "glyph_cluster_candidate", "composite_glyph_cluster_v1",
                                      {"space": "pdf_pt_bl", "bbox": cluster["sample_rect"], "coordinate_source": "native", "origin_box": "cropbox", "transform_id": "native-unrotated-v1", "rounding_precision_pt": 0.0001},
                                      {"size_pt": cluster["size_pt"], "inner_count": cluster["inner_count"], "count": cluster["count"], "device_candidate": False}))

    relation_pages: set[int] = set()
    relation_counts: dict[str, int] = {}
    relation_routes = {"busbar_relation": ("native", "vector_long_line_v1"), "native_material_text": ("native", "pdf_text_material_keyword_v1"), "material_observation": ("local_ocr", "rapidocr_material_keyword_v1")}
    if relations_arg:
        relations = read_json(Path(relations_arg) / "relation-results.json")
        for number_key, page_result in relations.items():
            number = int(number_key)
            relation_pages.add(number)
            page_id = page_ids[number]
            for item in page_result["observations"]:
                kind = item["kind"]
                route, component = relation_routes[kind]
                relation_counts.setdefault(kind, 0)
                extra = {key: value for key, value in item.items() if key not in {"kind", "evidence", "device_candidate"}}
                key = json.dumps([number, kind, [round(value, 2) for value in item["evidence"]["bbox"]], extra], ensure_ascii=False, sort_keys=True)
                observation = make_observation(stable_id("obs-relation", key), route, page_id, number, kind, item.get("raw_text", ""), item["evidence"], component)
                observation["raw"] = {"text": item.get("raw_text", ""), "device_candidate": False, **extra}
                observation["producer"]["source_round"] = "relations"
                add(observation)
                relation_counts[kind] += 1

    result["source_observations"] = observations
    result["evidence"] = evidence_records
    result["derived_entities"] = entities
    result["equipment_items"] = items
    result["run"]["integration"] = "development_symbols_and_relations"
    result["run"]["read_run_performed"] = False
    result["coverage"]["symbol_scope"] = {
        "pages": sorted(symbol_pages), "glyph_specs": list(CORROBORATION), "entity_counts_by_kind": entity_counts,
        "meaning": "named glyph candidates (ups, transformer, generator, breaker) by vector shape features, corroborated by rendered template or adjacent OCR text before becoming entities; uncorroborated candidates stay observations; all pending",
        "not_claimed": ["no device absence from missing glyphs", "no capacity from adjacent text", "no cross-volume generalization"],
    }
    result["coverage"]["relation_scope"] = {
        "pages": sorted(relation_pages), "observation_counts": relation_counts, "device_candidates_created": 0,
        "meaning": "busbar long-line and cable-tray material text observations only; never device candidates",
    }
    checks["equipment_items"] = items
    write_json(output / "input-manifest.json", {**manifest, "integration": "development_symbols_and_relations_no_read_run"})
    write_json(output / "checks.json", checks)
    write_jsonl(output / "entities.jsonl", entities)
    write_json(output / "symbol-step.json", {"symbol_pages": sorted(symbol_pages), "relation_pages": sorted(relation_pages), "relation_counts": relation_counts, "entity_count": len(entities), "candidate_count": len(items), "human_gates": "all_pending"})
    write_json(output / "gates.json", [{"gate_id": key, "name": name, "status": "pending"} for key, name in [("G1", "图包与图号索引"), ("G2", "实体归并与数量口径"), ("G3", "规则卡及适用性"), ("G4", "最终清单与导出")]])
    write_jsonl(output / "audit.jsonl", [])
    errors = validate_result(result)
    if errors:
        raise ValueError("invalid integrated result: " + "; ".join(errors))
    result_hash = write_json(output / "result.json", result)
    (output / "result.sha256").write_text(f"{result_hash}  result.json\n", encoding="utf-8")
    export_csv(output, result)
    return {"output_dir": str(output), "candidate_count": len(items), "entity_count": len(entities), "entity_counts_by_kind": entity_counts, "symbol_pages": sorted(symbol_pages), "relation_pages": sorted(relation_pages), "relation_counts": relation_counts, "result_sha256": result_hash, "human_gates": "all_pending", "read_run_performed": False}


def add_symbol_integrate_parser(subparsers) -> None:
    parser = subparsers.add_parser("symbols-integrate", help="attach development glyph candidates and relation observations to a run without a new read run")
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--symbols-dir", action="append", required=True)
    parser.add_argument("--relations-dir")
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(integrate_symbols(args.run_dir, args.symbols_dir, args.relations_dir, args.output_dir), ensure_ascii=False)))
