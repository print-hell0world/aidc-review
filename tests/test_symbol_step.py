from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aidc_review.artifacts import validate_result
from aidc_review.config import ROUTE_IDS
from aidc_review.manifest import parse_pages
from aidc_review.symbol_step import integrate_symbols


def _evidence(x0: float, y0: float) -> dict:
    return {"space": "pdf_pt_bl", "bbox": [x0, y0, x0 + 20, y0 + 40], "coordinate_source": "native", "origin_box": "cropbox", "transform_id": "t", "rounding_precision_pt": 0.0001}


def _base_run(tmp: Path, pages: list[int]) -> Path:
    run_dir = tmp / "round-1"
    run_dir.mkdir()
    result = {
        "schema_version": "aidc-extraction/0.2",
        "run": {"run_id": "dev", "round_id": 1, "mode": "development"},
        "documents": [], "pages": [{"page_id": f"strong-current:p{n:03d}", "physical_page": n} for n in pages],
        "evidence": [], "source_observations": [], "derived_entities": [], "title_fields": [],
        "equipment_items": [], "review_issues": [], "rule_evaluations": [], "baseline_pending": [],
        "coverage": {"requested_scope": {"mode": "development", "pages": pages}},
        "human_review": [],
        "routes": {route: {"route_id": route, "status": "blocked" if route == "multimodal" else "completed", "pages": []} for route in ROUTE_IDS},
        "warnings": [], "telemetry": {},
    }
    (run_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")
    (run_dir / "checks.json").write_text("{}", encoding="utf-8")
    (run_dir / "input-manifest.json").write_text(json.dumps({"run_id": "dev", "round_id": 1, "mode": "development", "pages": result["pages"]}), encoding="utf-8")
    return run_dir


def _glyph(kind: str, x0: float, y0: float, **extra) -> dict:
    return {"kind": kind, "bbox": [x0, y0, x0 + 20, y0 + 40], "inner_count": 4, "evidence": _evidence(x0, y0), **extra}


def _symbols_dir(tmp: Path) -> Path:
    symbols = tmp / "symbols"
    symbols.mkdir()
    ups = {"vector_count_page": 2, "vector_count": 2, "render_count": 2,
           "vector": [_glyph("ups", 100, 100), _glyph("ups", 300, 100)],
           "render": [{"kind": "ups", "bbox": [0, 0, 0, 0], "score": 0.98, "scale": 1.0, "evidence": _evidence(101, 101)},
                      {"kind": "ups", "bbox": [0, 0, 0, 0], "score": 0.97, "scale": 1.0, "evidence": _evidence(301, 101)}]}
    transformer = {"vector_count_page": 2, "vector_count": 2, "render_count": 1,
                   "vector": [_glyph("transformer", 500, 500, corroborated_by_template=True, adjacent_texts=["MLVR303-3A-TR17", "3150kVA"]),
                              _glyph("transformer", 600, 500, corroborated_by_template=False, adjacent_texts=[])],
                   "render": [{"kind": "transformer", "bbox": [0, 0, 0, 0], "score": 0.9, "scale": 1.0, "evidence": _evidence(501, 501)}]}
    breaker = {"vector_count_page": 2, "vector_count": 2, "render_count": 0,
               "vector": [_glyph("breaker", 700, 700, in_group=True, adjacent_texts=["KB1"]), _glyph("breaker", 800, 700, in_group=False, adjacent_texts=[])],
               "render": []}
    generator = {"vector_count_page": 1, "vector_count": 1, "render_count": 1,
                 "vector": [_glyph("generator", 900, 900, corroborated_by_template=True)], "render": [{"kind": "generator", "bbox": [0, 0, 0, 0], "score": 0.95, "scale": 1.0, "evidence": _evidence(901, 901)}]}
    pages = {
        17: {"vector_count_page": 2, "vector_count": 2, "render_count": 2, **ups, "specs": {"ups": {}, "transformer": {}, "breaker": {}, "generator": {}},
             "candidates": {"ups": {"vector": ups["vector"], "render": ups["render"]}, "transformer": {"vector": transformer["vector"], "render": transformer["render"]},
                            "breaker": {"vector": breaker["vector"], "render": []}, "generator": {"vector": generator["vector"], "render": generator["render"]}},
             "clusters": [{"size_pt": [260, 90], "inner_count": 30, "count": 18, "sample_rect": [500, 500, 760, 590]}]},
        8: {"vector_count_page": 0, "vector_count": 0, "render_count": 0, "vector": [], "render": [], "candidates": {"ups": {"vector": [], "render": []}, "transformer": {"vector": [], "render": []}, "breaker": {"vector": [], "render": []}, "generator": {"vector": [], "render": []}},
             "clusters": [{"size_pt": [170, 280], "inner_count": 8, "count": 12, "sample_rect": [10, 10, 180, 290]}]},
    }
    (symbols / "symbol-results.json").write_text(json.dumps({str(k): v for k, v in pages.items()}), encoding="utf-8")
    return symbols


def _relations_dir(tmp: Path) -> Path:
    relations = tmp / "relations"
    relations.mkdir()
    pages = {8: {"page_type": "busbar_plan", "observation_count": 2, "device_candidates_created": 0, "observations": [
        {"kind": "busbar_relation", "device_candidate": False, "length_pt": 120.0, "evidence": _evidence(0, 0)},
        {"kind": "material_observation", "device_candidate": False, "raw_text": "UPS电缆桥架", "reason_code": "CABLE_TRAY_MATERIAL_ONLY", "confidence": 0.9, "evidence": _evidence(50, 50)},
        {"kind": "native_material_text", "device_candidate": False, "raw_text": "GYCT-", "reason_code": "CABLE_TRAY_MATERIAL_ONLY", "confidence": None, "evidence": _evidence(70, 70)},
    ]}}
    (relations / "relation-results.json").write_text(json.dumps({str(k): v for k, v in pages.items()}), encoding="utf-8")
    return relations


class DevelopmentPageSetTests(unittest.TestCase):
    def test_development_pages_exclude_locked_and_boundary(self):
        self.assertEqual(parse_pages("5,8", "development"), (5, 8))
        self.assertEqual(len(parse_pages(None, "development")), 16)
        with self.assertRaises(ValueError):
            parse_pages("11", "development")
        with self.assertRaises(ValueError):
            parse_pages("25", "development")

    def test_only_practice_and_development_runs_are_allowed(self):
        from aidc_review.config import RUNNABLE_MODES
        self.assertIn("development", RUNNABLE_MODES)
        self.assertNotIn("locked", RUNNABLE_MODES)
        self.assertNotIn("boundary", RUNNABLE_MODES)


class IntegrateSymbolsTests(unittest.TestCase):
    def test_glyphs_become_pending_candidates_and_relations_stay_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            base = _base_run(tmp, [8, 17])
            output = tmp / "out"
            summary = integrate_symbols(str(base), [str(_symbols_dir(tmp))], str(_relations_dir(tmp)), str(output))
            result = json.loads((output / "result.json").read_text(encoding="utf-8"))
            self.assertTrue((output / "result.sha256").exists())
            self.assertTrue((output / "exports" / "equipment-items.csv").exists())
            self.assertEqual(validate_result(result), [])
        self.assertEqual(summary["candidate_count"], 5)
        self.assertEqual(summary["entity_count"], 5)
        items = result["equipment_items"]
        self.assertTrue(all(item["status"] == "pending" and item["human_review"]["state"] == "pending" for item in items))
        self.assertEqual(sorted(item["name_raw"] for item in items), ["UPS", "UPS", "breaker", "generator", "transformer"])
        by_name = {}
        for entity in result["derived_entities"]:
            by_name.setdefault(entity["name_raw"], []).append(entity)
        self.assertTrue(all(len(e["member_observation_ids"]) == 2 and e["corroborated_by_both_routes"] for e in by_name["UPS"]))
        self.assertEqual(len(by_name["transformer"]), 1)
        self.assertEqual(by_name["transformer"][0]["adjacent_texts"], ["MLVR303-3A-TR17", "3150kVA"])
        self.assertEqual(len(by_name["breaker"]), 1)
        self.assertEqual(by_name["breaker"][0]["member_observation_ids"][0].startswith("obs-symbol"), True)
        self.assertEqual(summary["entity_counts_by_kind"], {"UPS": 2, "transformer": 1, "breaker": 1, "generator": 1})
        kinds = sorted({o["kind"] for o in result["source_observations"]})
        self.assertEqual(kinds, ["breaker_glyph_candidate", "busbar_relation", "generator_glyph_candidate", "generator_glyph_template_match", "glyph_cluster_candidate", "material_observation", "native_material_text", "transformer_glyph_candidate", "transformer_glyph_template_match", "ups_glyph_candidate", "ups_glyph_template_match"])
        breaker_observations = [o for o in result["source_observations"] if o["kind"] == "breaker_glyph_candidate"]
        self.assertEqual(len(breaker_observations), 2)
        uncorroborated = [o for o in result["source_observations"] if o["kind"] == "transformer_glyph_candidate"]
        self.assertEqual(len(uncorroborated), 2)
        self.assertTrue(all(o["route_id"] in ROUTE_IDS for o in result["source_observations"]))
        routes_by_kind = {o["kind"]: o["route_id"] for o in result["source_observations"]}
        self.assertEqual(routes_by_kind["busbar_relation"], "native")
        self.assertEqual(routes_by_kind["native_material_text"], "native")
        self.assertEqual(routes_by_kind["material_observation"], "local_ocr")
        relations = [o for o in result["source_observations"] if o["kind"] in ("busbar_relation", "material_observation", "native_material_text")]
        self.assertTrue(all(o["raw"]["device_candidate"] is False for o in relations))
        self.assertEqual(result["coverage"]["symbol_scope"]["pages"], [8, 17])
        self.assertEqual(result["coverage"]["relation_scope"]["device_candidates_created"], 0)


if __name__ == "__main__":
    unittest.main()
