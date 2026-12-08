from __future__ import annotations

import argparse

from .artifacts import add_assemble_parser
from .checks import add_check_parser
from .equipment_step import add_equipment_integrate_parser
from .manifest import add_prepare_parser
from .routes import add_run_parser
from .relations import add_relations_parser
from .round8_labels import add_round8_parser
from .server import add_serve_parser
from .showcase import add_showcase_parser
from .symbols import add_auto_symbol_parser, add_symbol_parser
from .symbol_report import add_symbol_report_parser
from .symbol_step import add_symbol_integrate_parser
from .system_region import add_system_region_parser
from .title_region import add_title_integrate_parser, add_title_region_parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aidc-review", description="AIDC public technical-spike prototype")
    subparsers = parser.add_subparsers(dest="command", required=True)
    add_prepare_parser(subparsers)
    add_run_parser(subparsers)
    add_assemble_parser(subparsers)
    add_check_parser(subparsers)
    add_serve_parser(subparsers)
    add_title_region_parser(subparsers)
    add_title_integrate_parser(subparsers)
    add_system_region_parser(subparsers)
    add_round8_parser(subparsers)
    add_equipment_integrate_parser(subparsers)
    add_symbol_parser(subparsers)
    add_relations_parser(subparsers)
    add_auto_symbol_parser(subparsers)
    add_symbol_report_parser(subparsers)
    add_symbol_integrate_parser(subparsers)
    add_showcase_parser(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.handler(args)
        return 0
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
