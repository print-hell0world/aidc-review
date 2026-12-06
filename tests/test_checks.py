from __future__ import annotations

import unittest

from aidc_review.checks import boundary_evaluation, directory_title_evaluation, elec02_insufficient, equipment_tags, page11_evaluation, reconcile_entities
from aidc_review.title_region import TITLE_TRUTH


def entity(entity_id: str, tag: str, values: list[str]):
    return {
        "entity_id": entity_id, "tag": tag, "capacity_candidates": values,
        "physical_pages": [3, 23], "evidence_ids": ["ev-1", "ev-2"],
    }


class CheckTests(unittest.TestCase):
    def test_same_tag_capacity_mismatch_is_candidate(self):
        issues = reconcile_entities([entity("ent-1", "MLVR103-16A-TR01", ["3150KVA", "3500KVA"])], [])
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["status"], "needs_human_confirmation")

    def test_same_capacity_different_tags_are_not_globally_paired(self):
        entities = [entity("ent-1", "MLVR103-16A-TR01", ["3150KVA"]), entity("ent-2", "MLVR301-1A-TR01", ["3150KVA"])]
        self.assertEqual(reconcile_entities(entities, []), [])
        linked = reconcile_entities(entities, [{"left": entities[0]["tag"], "right": entities[1]["tag"]}])
        self.assertEqual(len(linked), 1)

    def test_elec02_has_three_specific_gaps(self):
        result = elec02_insufficient()
        self.assertEqual(result["result"], "insufficient_information")
        self.assertEqual(len(result["missing"]), 3)

    def test_page11_is_explicit_not_applicable(self):
        result = page11_evaluation(11)
        self.assertEqual(result["result"], "not_applicable")
        self.assertEqual(result["equipment_items"], [])

    def test_boundary_requires_direct_page25_evidence(self):
        item = {"physical_page": 25, "observation_id": "obs-1", "raw": {"text": "02-DE-A01"}}
        result = boundary_evaluation([item])
        self.assertEqual(result["result"], "satisfied")
        self.assertEqual(result["second_package_subitem"], "02")
        self.assertEqual(result["first_package_sheet_count"], 23)
        self.assertEqual(boundary_evaluation([])["result"], "cannot_determine")

    def test_equipment_tag_extraction(self):
        self.assertEqual(equipment_tags("MLVR301-1A-TR01 3150kVA"), ["MLVR301-1A-TR01"])

    def test_corrected_directory_and_title_fields_match(self):
        truth = TITLE_TRUTH[8]
        fields = {key: {"value": value, "status": "candidate", "evidence_ids": ["ev-1"]} for key, value in truth.items()}
        result = directory_title_evaluation([], [{"physical_page": 8, "fields": fields}])
        self.assertEqual(result["result"], "satisfied")
        self.assertEqual(result["coverage_gaps"], [])


if __name__ == "__main__":
    unittest.main()
