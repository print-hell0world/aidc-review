from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from .io import read_json, write_json


def agreement_sample(candidates: list[dict], limit: int = 5) -> list[dict]:
    return sorted(candidates, key=lambda item: item["bbox"][0])[:limit]


def fallback_summary(result: dict | None) -> str:
    if not result:
        return "未调用"
    candidates = [item for item in result.get("observations", []) if "UPS" in item["raw_text"].upper()]
    if not candidates:
        return "无 UPS 候选"
    sample = "；".join(sorted({item["raw_text"] for item in candidates}))
    return f"{len(candidates)} 个文字候选（{sample}）；坐标缺失或无效"

    return sorted(candidates, key=lambda item: item["bbox"][0])[:limit]


def build_spot_check_rows(results: dict, fallback: dict) -> list[dict]:
    rows = []
    for number in sorted(results, key=int):
        result = results[number]
        vector_count, render_count = result["vector_count"], result["render_count"]
        disagreement = vector_count != render_count
        fallback_result = fallback.get(number) or fallback.get(str(number))
        fallback_candidates = [] if not fallback_result else [item for item in fallback_result.get("observations", []) if "UPS" in item["raw_text"].upper()]
        candidates = result["render"] if disagreement else agreement_sample(result["render"])
        for index, candidate in enumerate(candidates, 1):
            rows.append({
                "check_id": f"P{number}-R2-{index:02d}",
                "physical_page": number,
                "scope": "count_disagreement" if disagreement else "agreement_sample",
                "expected_detail_count": 10,
                "vector_count": vector_count,
                "render_count": render_count,
                "fallback_glm_count": len(fallback_candidates),
                "candidate_kind": "ups",
                "candidate_ref": f"R2-{index:02d}",
                "raw_text": "",
                "render_bbox_pdf_pt_bl": json.dumps(candidate["evidence"]["bbox"], ensure_ascii=False),
                "vector_bbox_pdf_pt_bl": "",
                "fallback_bbox_pdf_pt_bl": "",
                "commander_result": "",
                "commander_notes": "",
            })
        for index, candidate in enumerate(fallback_candidates, 1):
            rows.append({
                "check_id": f"P{number}-GLM-{index:02d}",
                "physical_page": number,
                "scope": "fallback_candidate",
                "expected_detail_count": 10,
                "vector_count": vector_count,
                "render_count": render_count,
                "fallback_glm_count": len(fallback_candidates),
                "candidate_kind": "ups_label_candidate",
                "candidate_ref": f"GLM-{index:02d}",
                "raw_text": candidate["raw_text"],
                "render_bbox_pdf_pt_bl": "",
                "vector_bbox_pdf_pt_bl": "",
                "fallback_bbox_pdf_pt_bl": json.dumps(candidate["evidence"].get("bbox"), ensure_ascii=False),
                "commander_result": "",
                "commander_notes": "",
            })
    return rows


def write_symbol_reports(input_arg: str, fallback_arg: str, output_arg: str) -> dict:
    input_dir, fallback_dir, output_dir = Path(input_arg), Path(fallback_arg), Path(output_arg)
    results = read_json(input_dir / "symbol-results.json")
    fallback = read_json(fallback_dir / "fallback-results.json") if (fallback_dir / "fallback-results.json").exists() else {}
    rows = build_spot_check_rows(results, fallback)
    output_dir.mkdir(parents=True, exist_ok=True)
    fields = ["check_id", "physical_page", "scope", "expected_detail_count", "vector_count", "render_count", "fallback_glm_count", "candidate_kind", "candidate_ref", "raw_text", "render_bbox_pdf_pt_bl", "vector_bbox_pdf_pt_bl", "fallback_bbox_pdf_pt_bl", "commander_result", "commander_notes"]
    with (output_dir / "symbol-spot-check-2026-12-07.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    lines = [
        "# 图示符号双路线对比（UPS）",
        "",
        "范围：开发页 17–22 的设备明细区域；考卷页未使用。R1 为 PDF 矢量外框＋内部 quad，R2 为渲染模板匹配，R3 只对 R1 失败小块补候选。",
        "",
        "| 页 | R1 矢量候选 | R2 渲染候选 | R3 补充 | 判读 |",
        "|---:|---:|---:|---|---|",
    ]
    for number in sorted(results, key=int):
        result = results[number]
        fallback_result = fallback.get(number) or fallback.get(str(number))
        count = 0 if not fallback_result else len([item for item in fallback_result.get("observations", []) if "UPS" in item["raw_text"].upper()])
        verdict = "数量一致，仍需抽查" if result["vector_count"] == result["render_count"] else "R1 不足／结构差异，需全组抽查"
        lines.append(f"| {number} | {result['vector_count']} | {result['render_count']} | {count} | {verdict} |")
    lines += [
        "",
        "## R3 补充实际输出",
        "",
        "| 页 | R3 结果 |",
        "|---:|---|",
    ]
    for number in sorted(results, key=int):
        fallback_result = fallback.get(number) or fallback.get(str(number))
        lines.append(f"| {number} | {fallback_summary(fallback_result)} |")
    lines += [
        "",
        "R3 在页 17、22 返回的 UPS 容量分别为 50／60kVA，与图面 UPS/600kVA 不符；页 19 无输出，页 21 无 UPS 候选。所有补充均不得用于补齐清单。",
        "",
        "## 结论边界",
        "",
        "- R2 的数量相同不等于设备真值；抽查必须确认图形类别、位置和是否为文字／线段误报。",
        "- R1 在部分页漏掉整组 UPS，说明 PDF 外框和内部结构会随模板变化；不能用 R1 的缺省去证明设备不存在。",
        "- R3 只在 R1 失败小块使用；GLM 文字和坐标仍需独立核验，未自动并入设备清单。",
        "- 母线未作为设备识别，只保留后续拓扑关系。",
        "",
        f"抽查表：`symbol-spot-check-2026-12-07.csv`，共 {len(rows)} 条。分歧页全查；其他一致页每类抽查 5 个（达到 20% 以上）。",
    ]
    (output_dir / "symbol-comparison-2026-12-07.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"comparison": str(output_dir / "symbol-comparison-2026-12-07.md"), "spot_check": str(output_dir / "symbol-spot-check-2026-12-07.csv"), "row_count": len(rows)}


def add_symbol_report_parser(subparsers) -> None:
    parser = subparsers.add_parser("symbol-report", help="write UPS route comparison and commander spot-check table")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--fallback-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.set_defaults(handler=lambda args: print(json.dumps(write_symbol_reports(args.input_dir, args.fallback_dir, args.output_dir), ensure_ascii=False)))
