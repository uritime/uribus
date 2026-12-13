"""Command line access to the URI Bus record query surface."""

from __future__ import annotations

import argparse
import importlib.metadata
import sys
from pathlib import Path
from typing import List, Optional

from .cli_common import (
    add_query_arguments,
    add_tui_arguments,
    default_record_paths,
    load_stdin_records,
    normalize_dash_values,
    query_options_from_args,
)
from .query import format_rows, query_paths, run_query
from .records import RecordError, expand_record_paths
from .tui import run_tui


def _resolve_version() -> str:
    try:
        return importlib.metadata.version("uribus")
    except importlib.metadata.PackageNotFoundError:
        version_file = Path(__file__).resolve().parents[2] / "VERSION"
        if version_file.is_file():
            return version_file.read_text(encoding="utf-8").strip()
        return "0.0.0+unknown"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="uribus", description="UriBus record streams: SQL query and live TUI")
    parser.add_argument("--version", action="version", version=f"%(prog)s {_resolve_version()}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_query = sub.add_parser("query", help="Run the shared SQL subset over JSONL streams")
    add_query_arguments(p_query)

    p_tui = sub.add_parser("tui", help="Live-tail JSONL streams in a terminal UI")
    add_tui_arguments(p_tui)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(normalize_dash_values(argv))
    try:
        if args.command == "query":
            paths = list(args.paths) or default_record_paths()
            if args.stdin and paths:
                parser.error("--stdin cannot be combined with --path")
            if args.stdin:
                records = load_stdin_records()
                result = run_query(records, args.sql, **query_options_from_args(args))
            elif paths:
                result = query_paths(paths, args.sql, **query_options_from_args(args))
            else:
                parser.error("Provide --path, --stdin, or URIBUS_RECORD_PATH")
                return 2
            output = format_rows(result.rows, args.format)
            if output:
                print(output)
            return 0
        if args.command == "tui":
            paths = list(args.paths) or default_record_paths()
            if not paths:
                parser.error("Provide --path or URIBUS_RECORD_PATH")
                return 2
            resolved = expand_record_paths(paths)
            return run_tui(
                resolved,
                refresh_seconds=args.refresh,
                initial_sort=args.sort,
                group_by_run=args.group_by_run,
                export_path=args.export,
                title=args.title,
            )
    except (RecordError, ValueError) as exc:
        print(f"uribus: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
