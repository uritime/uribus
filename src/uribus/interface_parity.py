"""Deterministic query interface parity checker for URIBus (BUS-013)."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

SCHEMA = "uritime.uribus.interface-parity/v1"
_CLI_OPTION_FLAGS = {
    "engine": "--engine",
    "sort": "--sort",
    "limit": "--limit",
    "run_id": "--run-id",
    "kind": "--kind",
    "status": "--status",
    "stage": "--stage",
    "source": "--source",
    "ticket": "--ticket",
    "repo": "--repo",
    "since": "--since",
    "until": "--until",
    "text": "--text",
}


def _canonical_rows(rows: Any) -> str:
    return json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _error_core(message: str | None) -> str:
    text = (message or "").strip()
    if text.startswith("uribus: "):
        text = text[len("uribus: "):]
    head, separator, tail = text.partition(": ")
    if separator and head and head.replace("_", "").isalnum() and head[0].isupper():
        text = tail
    return text.strip()


def _cli_arguments(paths: list[Path], sql: str, options: Mapping[str, Any]) -> list[str]:
    arguments = ["query", sql, "--format", "jsonl"]
    for path in paths:
        arguments.extend(("--path", str(path)))
    for key, value in options.items():
        if value is None or key not in _CLI_OPTION_FLAGS:
            continue
        flag = _CLI_OPTION_FLAGS[key]
        if key in {"kind", "status"} and isinstance(value, (list, tuple)):
            for item in value:
                arguments.extend((flag, str(item)))
        else:
            arguments.extend((flag, str(value)))
    return arguments


def _run_python(paths: list[Path], sql: str, options: Mapping[str, Any]) -> dict[str, Any]:
    from .query import query_paths

    try:
        result = query_paths(paths, sql, **dict(options))
    except Exception as exc:  # noqa: BLE001 - parity captures failure
        return {"available": True, "ok": False, "rows": None, "error": f"{type(exc).__name__}: {exc}"}
    return {"available": True, "ok": True, "rows": result.rows, "error": None}


def _run_cli(paths: list[Path], sql: str, options: Mapping[str, Any]) -> dict[str, Any]:
    from .cli import main as cli_main

    stdout = io.StringIO()
    stderr = io.StringIO()
    try:
        with redirect_stdout(stdout), redirect_stderr(stderr):
            returncode = cli_main(_cli_arguments(paths, sql, options))
    except SystemExit as exc:  # pragma: no cover - argparse exits
        returncode = int(exc.code or 0)
    output = stdout.getvalue()
    error = stderr.getvalue().strip()
    if returncode == 0:
        rows = []
        try:
            for line in output.splitlines():
                if line.strip():
                    rows.append(json.loads(line))
        except ValueError as exc:
            return {"available": True, "ok": False, "rows": None, "returncode": returncode, "error": f"invalid CLI output: {exc}"}
        return {"available": True, "ok": True, "rows": rows, "returncode": 0, "error": None}
    return {"available": True, "ok": False, "rows": None, "returncode": returncode, "error": error or f"exit {returncode}"}


def _run_apifit(paths: list[Path], sql: str, options: Mapping[str, Any]) -> dict[str, Any]:
    try:
        from .query_api import prepare_query, query_request
    except ImportError:
        return {"available": False, "ok": None, "rows": None, "error": "apifit unavailable"}
    arguments: dict[str, Any] = {"sql": sql}
    for key, value in options.items():
        if value is None or key not in _CLI_OPTION_FLAGS:
            continue
        arguments[key] = list(value) if isinstance(value, tuple) else value
    try:
        prepare_query(arguments)
        result = query_request(paths, arguments)
    except ModuleNotFoundError as exc:
        if exc.name in {"apifit", "apifit.engine"}:
            return {"available": False, "ok": None, "rows": None, "error": "apifit unavailable"}
        return {"available": True, "ok": False, "rows": None, "error": f"{type(exc).__name__}: {exc}"}
    except Exception as exc:  # noqa: BLE001 - parity captures failure
        return {"available": True, "ok": False, "rows": None, "error": f"{type(exc).__name__}: {exc}"}
    return {"available": True, "ok": True, "rows": result.rows, "error": None}


def check_query_parity(
    paths: Iterable[str | Path],
    sql: str,
    *,
    options: Mapping[str, Any] | None = None,
    include_cli: bool = True,
    include_apifit: bool = True,
) -> dict[str, Any]:
    """Compare Python, CLI and optional ApiFit query outputs and failures."""
    selected_paths = [Path(path) for path in paths]
    if not selected_paths:
        raise ValueError("paths must not be empty")
    if not isinstance(sql, str) or not sql.strip():
        raise ValueError("sql must be a non-empty string")
    effective_options = dict(options or {})
    surfaces: dict[str, dict[str, Any]] = {"python": _run_python(selected_paths, sql, effective_options)}
    if include_cli:
        surfaces["cli"] = _run_cli(selected_paths, sql, effective_options)
    if include_apifit:
        surfaces["apifit"] = _run_apifit(selected_paths, sql, effective_options)
    available = {name: result for name, result in surfaces.items() if result.get("available") is not False}
    reference = available["python"]
    differences: list[str] = []
    for name, result in available.items():
        if name == "python":
            continue
        if result["ok"] != reference["ok"]:
            differences.append(f"{name}: status mismatch")
            continue
        if reference["ok"]:
            if _canonical_rows(result["rows"]) != _canonical_rows(reference["rows"]):
                differences.append(f"{name}: row mismatch")
        elif _error_core(result.get("error")) != _error_core(reference.get("error")):
            differences.append(f"{name}: error message mismatch")
    return {
        "schema": SCHEMA,
        "sql": sql,
        "options": effective_options,
        "ok": not differences,
        "surfaces": surfaces,
        "differences": differences,
    }


__all__ = ["SCHEMA", "check_query_parity"]
