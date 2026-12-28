"""Optional ApiFit adapter for read-only CoTutorial queries (apifit 0.4.1).

The host selects local run files. A transport request can only narrow the
query over those files. No URI, path, SQL engine or executable is accepted.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from importlib import import_module
from pathlib import Path
from typing import Any

from .query import QueryResult, parse_query, query_paths

APIFIT_PROFILE_MODULES: tuple[str, ...] = (
    "apifit.engine",
    "apifit.mapping",
    "jsonschema",
)


def apifit_profile_status() -> dict[str, Any]:
    """Report availability of the optional ApiFit query translation profile without executing queries."""
    available: list[str] = []
    missing: list[str] = []
    for mod in APIFIT_PROFILE_MODULES:
        try:
            import_module(mod)
        except ModuleNotFoundError:
            missing.append(mod)
        else:
            available.append(mod)
    return {
        "ready": len(missing) == 0,
        "requiredModules": list(APIFIT_PROFILE_MODULES),
        "available": available,
        "missing": missing,
        "optionalExtra": "apifit-profile",
        "wheelRequirements": "tests/apifit/requirements.txt",
        "executionAuthority": False,
    }


def _load_apifit_fit() -> Any:
    """Import `apifit.engine.fit` directly to avoid PEP 420 shadowing by `tests/apifit/`."""
    try:
        engine = import_module("apifit.engine")
        import_module("jsonschema")
        return engine.fit
    except ModuleNotFoundError as exc:
        if exc.name not in ("apifit", "apifit.engine", "jsonschema"):
            raise
        raise ModuleNotFoundError(
            "ApiFit query translation requires the shared apifit-profile extra "
            "(pip install -e '.[apifit-profile]') and the optional ApiFit wheel "
            "(tests/apifit/requirements.txt); missing: " + (exc.name or "apifit.engine"),
            name=exc.name or "apifit.engine",
        ) from exc


def query_tool() -> dict[str, Any]:
    """Return a fresh MCP input contract for the local JSONL query handler."""
    string = {"type": "string", "minLength": 1}
    values = {"oneOf": [string, {"type": "array", "items": string, "minItems": 1}]}
    properties = {
        key: dict(string) for key in
        ("sql", "run_id", "stage", "source", "ticket", "repo", "since", "until", "text", "sort")
    }
    properties.update(kind=values, status=values, limit={"type": "integer", "minimum": 1, "maximum": 1000})
    return {
        "name": "uribus_query",
        "annotations": {"readOnlyHint": True, "destructiveHint": False},
        "inputSchema": {"type": "object", "properties": properties, "additionalProperties": False},
    }


def prepare_query(arguments: Mapping[str, Any]) -> dict[str, Any]:
    """Compile camelCase or native filters into an inert MCP call, without file access."""
    if not isinstance(arguments, Mapping):
        raise TypeError("query arguments must be a mapping")
    fit = _load_apifit_fit()

    source = query_tool()
    props = source["inputSchema"]["properties"]
    props["runId"] = props["run_id"]
    props["query"] = {**props["sql"], "x-apifit-key": "sql"}
    plan = fit({"tools": [source]}, {"tools": [query_tool()]}, source["name"], dict(arguments), via="mcp")
    options = plan["request"]["params"]["arguments"]
    sql_limit = parse_query(options.get("sql", "select *")).limit
    if sql_limit is None or sql_limit > options.get("limit", 1000):
        options.setdefault("limit", 1000)
    else:
        # A query may explicitly request LIMIT 0, which an override would widen.
        options.pop("limit", None)
    return plan


def query_request(paths: Iterable[str | Path], arguments: dict[str, Any]) -> QueryResult:
    """Execute through the shared SELECT grammar. Limit transported results to 1,000."""
    call = prepare_query(arguments)["request"]
    return query_paths(paths, **call["params"]["arguments"])
