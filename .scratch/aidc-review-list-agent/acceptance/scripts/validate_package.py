#!/usr/bin/env python3
"""Statically validate the acceptance package structure without running acceptance."""
from __future__ import annotations

import csv
import json
import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    "00-owner-one-page.md",
    "01-annotator-guide.md",
    "02-locked-run-process.md",
    "03-signer-checklist.md",
    "04-round-report-template.md",
    "templates/object-truth-template.csv",
    "templates/page-review-template.csv",
    "templates/directory-index-template.csv",
    "templates/page26-title-template.json",
    "templates/arbitration-comparison-template.csv",
    "templates/adjudication-log-template.json",
    "templates/session-input-manifest-template.json",
    "templates/round-ledger-template.csv",
    "scripts/start_locked_round.py",
    "scripts/validate_package.py",
]


def main() -> None:
    missing = [name for name in REQUIRED if not (ROOT / name).is_file()]
    if missing:
        raise SystemExit(f"missing files: {missing}")
    with (ROOT / "templates/directory-index-template.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 23, f"directory index must contain 23 rows, got {len(rows)}"
    assert [int(row["physical_page"]) for row in rows] == list(range(2, 25))
    with (ROOT / "templates/object-truth-template.csv").open(encoding="utf-8", newline="") as handle:
        objects = list(csv.DictReader(handle))
    assert len(objects) == 7, f"expected 7 locked pages, got {len(objects)}"
    with (ROOT / "templates/page26-title-template.json").open(encoding="utf-8") as handle:
        page26 = json.load(handle)
    assert page26["coordinate_space"] == "pdf_pt_bl"
    assert page26["physical_page"] == 26
    py_compile.compile(str(ROOT / "scripts/start_locked_round.py"), doraise=True)
    print(f"acceptance package validated: {len(REQUIRED)} required files, 7 locked pages, 23 index rows, page 26 template")


if __name__ == "__main__":
    main()
