"""Command line access to the URI Bus record query surface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, List, Optional

from .query import (
    SUPPORTED_OUTPUT_FORMATS,
    SUPPORTED_QUERY_ENGINES,
    format_rows,
    query_paths,
    run_query,
)
from .records import RecordError, expand_record_paths, normalize_record, read_jsonl
from .tui import run_tui


def _default_paths() -> list[str]:
    configured = os.environ.get("URIBUS_RECORD_PATH", "").strip()
    if configured:
        return [item for item in configured.split(os.pathsep) if item]
    return []


def _load_stdin() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for lineno, line in enumerate(sys.stdin, start=1):
        text = line.strip()
        if not text:
            continue
        try:
            records.append(normalize_record(json.loads(text), strict=False))
        except (json.JSONDecodeError, RecordError) as exc:
            raise RecordError(f"stdin:{lineno}: {exc}") from exc
    return records


def _query_options(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "engine": args.engine,
        "sort": args.sort,
        "limit": args.limit,
        "run_id": args.run_id,
        "kind": args.kind,
        "status": args.status,
        "stage": args.stage,
        "source": args.source,
        "ticket": args.ticket,
        "repo": args.repo,
        "since": args.since,
        "until": args.until,
        "text": args.text,
    }


def _add_query_arguments(parser: argparse.ArgumentParser, *, paths_required: bool) -> None:
    parser.add_argument("sql", nargs="?", default="select *", help="SQL subset (default: select *)")
    parser.add_argument(
        "--path",
        "--paths",
        dest="paths",
        action="append",
        default=[],
        help="JSONL file, directory or glob (repeatable; defaults to URIBUS_RECORD_PATH)",
    )
    parser.add_argument("--stdin", action="store_true", help="Read JSONL records from stdin")
    parser.add_argument("--format", choices=SUPPORTED_OUTPUT_FORMATS, default="table")
    parser.add_argument("--json", action="store_const", const="json", dest="format")
    parser.add_argument("--jsonl", action="store_const", const="jsonl", dest="format")
    parser.add_argument("--csv", action="store_const", const="csv", dest="format")
    parser.add_argument("--engine", choices=SUPPORTED_QUERY_ENGINES, default="sqlite")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--sort", default=None, help="Field sort, e.g. -urt_at")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--kind", action="append", default=None)
    parser.add_argument("--status", action="append", default=None)
    parser.add_argument("--stage", default=None)
    parser.add_argument("--source", default=None)
    parser.add_argument("--ticket", default=None)
    parser.add_argument("--repo", default=None)
    parser.add_argument("--since", default=None, help="Start time (ISO or now() - interval 24 hour)")
    parser.add_argument("--until", default=None, help="End time (ISO or now())")
    parser.add_argument("--text", default=None, help="Free-text filter over the serialized record")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="uribus", description="UriBus record streams: SQL query and live TUI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_query = sub.add_parser("query", help="Run the shared SQL subset over JSONL streams")
    _add_query_arguments(p_query, paths_required=False)

    p_tui = sub.add_parser("tui", help="Live-tail JSONL streams in a terminal UI")
    p_tui.add_argument("--path", "--paths", dest="paths", action="append", default=[])
    p_tui.add_argument("--refresh", type=float, default=1.0)
    p_tui.add_argument("--sort", default="-urt_at")
    p_tui.add_argument("--group-by-run", action="store_true")
    p_tui.add_argument("--export", default="uribus-export.jsonl")
    p_tui.add_argument("--title", default="UriBus")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "query":
            paths = list(args.paths) or _default_paths()
            if args.stdin and paths:
                parser.error("--stdin cannot be combined with --path")
            if args.stdin:
                records = _load_stdin()
                result = run_query(records, args.sql, **_query_options(args))
            elif paths:
                result = query_paths(paths, args.sql, **_query_options(args))
            else:
                parser.error("Provide --path, --stdin, or URIBUS_RECORD_PATH")
                return 2
            output = format_rows(result.rows, args.format)
            if output:
                print(output)
            return 0
        if args.command == "tui":
            paths = list(args.paths) or _default_paths()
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
