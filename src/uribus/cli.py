"""Command line access to the URI Bus record query surface."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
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
from .fluctuations import analyze_stream_fluctuations
from .live_client import DEFAULT_URIBUS_API_URL, call_uribus_procedure
from .query import format_rows, query_paths, run_query
from .records import RecordError, read_records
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

    p_audit = sub.add_parser("audit", help="Analyze short- vs long-term traffic fluctuations and schema drift")
    p_audit.add_argument("--path", "--paths", dest="paths", action="append", default=[])
    p_audit.add_argument("--stdin", action="store_true")
    p_audit.add_argument("--scope", dest="scope_prefix", default=None)
    p_audit.add_argument("--event-type", default=None)
    p_audit.add_argument("--short-minutes", type=int, default=60)
    p_audit.add_argument("--long-hours", type=int, default=24)
    p_audit.add_argument("--min-samples", type=int, default=5)
    p_audit.add_argument("--format", choices=("json", "text"), default="json")

    p_call = sub.add_parser("call", help="Invoke a live loopback UriBus procedure")
    p_call.add_argument("uri")
    p_call.add_argument("--arg-json", default="{}")
    p_call.add_argument("--api-url", default=DEFAULT_URIBUS_API_URL)
    p_call.add_argument("--principal", default="uribus:cli")
    p_call.add_argument("--timeout", type=float, default=15.0)
    p_call.add_argument("--tenant", default=None)
    p_call.add_argument("--idempotency-key", default=None, help="Replay the stored receipt when the key repeats")
    p_call.add_argument("--plan-only", action="store_true", help="Record the PLAN without running the handler")

    p_scope = sub.add_parser("scope", help="Read or update live hierarchical wellmanifest/scope standards")
    p_scope.add_argument("action", choices=("get", "set"))
    p_scope.add_argument("scope_uri")
    p_scope.add_argument("--profile-json", default="{}")
    p_scope.add_argument("--api-url", default=DEFAULT_URIBUS_API_URL)
    p_scope.add_argument("--principal", default="uribus:cli")
    p_scope.add_argument("--timeout", type=float, default=15.0)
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
                print(output, flush=True)
            return 0
        if args.command == "tui":
            paths = list(args.paths) or default_record_paths()
            if not paths:
                parser.error("Provide --path or URIBUS_RECORD_PATH")
                return 2
            return run_tui(
                paths,
                refresh_seconds=args.refresh,
                initial_sort=args.sort,
                group_by_run=args.group_by_run,
                export_path=args.export,
                title=args.title,
            )
        if args.command == "audit":
            paths = list(args.paths) or default_record_paths()
            if args.stdin and paths:
                parser.error("--stdin cannot be combined with --path")
            if args.stdin:
                recs = load_stdin_records()
            elif paths:
                recs = read_records(paths, strict=False)
            else:
                parser.error("Provide --path, --stdin, or URIBUS_RECORD_PATH")
                return 2
            report = analyze_stream_fluctuations(
                recs,
                scope_prefix=args.scope_prefix,
                event_type=args.event_type,
                short_window_seconds=args.short_minutes * 60,
                long_window_seconds=args.long_hours * 3600,
                min_samples=args.min_samples,
            )
            if args.format == "json":
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                print(
                    f"scope={report['scope_prefix'] or '*'} matched={report['records_matched']} "
                    f"short_err={report['short_window']['error_rate']} long_err={report['long_window']['error_rate']} "
                    f"anomalies={[a['code'] for a in report['anomalies']]}"
                )
            return 0
        if args.command == "call":
            raw_args = json.loads(args.arg_json)
            if not isinstance(raw_args, dict):
                raise ValueError("--arg-json must decode to a JSON object")
            receipt = call_uribus_procedure(
                args.api_url,
                args.uri,
                raw_args,
                principal=args.principal,
                timeout_seconds=args.timeout,
                tenant=args.tenant,
                idempotency_key=args.idempotency_key,
                plan_only=args.plan_only,
            )
            print(json.dumps(receipt, indent=2, ensure_ascii=False))
            return 0
        if args.command == "scope":
            profile = json.loads(args.profile_json)
            if not isinstance(profile, dict):
                raise ValueError("--profile-json must decode to a JSON object")
            profile["scope_uri"] = args.scope_uri
            uri = "proc://uribus/scope/standards/get" if args.action == "get" else "proc://uribus/scope/standards/set"
            call_args = {"scope_uri": args.scope_uri} if args.action == "get" else profile
            print(json.dumps(call_uribus_procedure(args.api_url, uri, call_args, principal=args.principal, timeout_seconds=args.timeout), indent=2, ensure_ascii=False))
            return 0
    except BrokenPipeError:
        # The reader (for example ``head``) closed early; keep the exit flush quiet.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except (RecordError, ValueError, RuntimeError, OSError) as exc:
        print(f"uribus: {exc}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
