"""Shared argparse and JSONL input helpers for UriBus query front ends."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from .query import SUPPORTED_OUTPUT_FORMATS, SUPPORTED_QUERY_ENGINES
from .records import RecordError, normalize_record


def default_record_paths(env_var: str = "URIBUS_RECORD_PATH") -> list[str]:
    configured = os.environ.get(env_var, "").strip()
    return [item for item in configured.split(os.pathsep) if item] if configured else []


def normalize_dash_values(values: list[str] | None) -> list[str]:
    """Accept ``--sort -urt_at`` while argparse would read the value as an option.

    ``None`` means the process arguments, as in ``ArgumentParser.parse_args``.
    """
    if values is None:
        values = sys.argv[1:]
    normalized: list[str] = []
    index = 0
    while index < len(values):
        token = values[index]
        if token == "--sort" and index + 1 < len(values) and values[index + 1].startswith("-"):
            normalized.append(f"--sort={values[index + 1]}")
            index += 2
            continue
        normalized.append(token)
        index += 1
    return normalized


def load_stdin_records() -> list[dict[str, Any]]:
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


def add_query_arguments(parser: argparse.ArgumentParser, *, include_paths: bool = True) -> None:
    """Attach the stable SQL-subset and output options to one parser."""
    parser.add_argument("sql", nargs="?", default="select *", help="SQL subset (default: select *)")
    if include_paths:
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


def add_tui_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--path", "--paths", dest="paths", action="append", default=[])
    parser.add_argument("--refresh", type=float, default=1.0)
    parser.add_argument("--sort", default="-urt_at")
    parser.add_argument("--group-by-run", action="store_true")
    parser.add_argument("--export", default="uribus-export.jsonl")
    parser.add_argument("--title", default="UriBus")


def query_options_from_args(args: argparse.Namespace) -> dict[str, Any]:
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
