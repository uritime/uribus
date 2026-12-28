"""Append-only JSONL record streams shared by URI Bus producers and readers.

The reader accepts both the original URTLog v2 envelope and the UriBus v1
envelope. The writer emits UriBus v1 by default while keeping every field of
the input record, so an existing producer can keep writing v2 until it adopts
the new schema explicitly.
"""

from __future__ import annotations

import glob
import json
import math
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

from .time import TimeValueError, format_us, parse_time_us

URIBUS_RECORD_SCHEMA = "uritime.uribus.record/v1"
LEGACY_RECORD_SCHEMA = "uritime.urtlog.record/v2"
TICKET_ENVELOPE_SCHEMA = "uritime.uribus.ticket-envelope/v1"
TICKET_BRIEF_SCHEMA = "uritime.uribus.ticket-brief/v1"
CONTINUOUS_AUDIT_SCHEMA = "uritime.uribus.continuous-audit/v1"
SUPPORTED_RECORD_SCHEMAS = (
    URIBUS_RECORD_SCHEMA,
    LEGACY_RECORD_SCHEMA,
    TICKET_ENVELOPE_SCHEMA,
    TICKET_BRIEF_SCHEMA,
    CONTINUOUS_AUDIT_SCHEMA,
)

_TIME_FIELDS = frozenset({"urt_at", "at", "time", "timestamp", "urt.at"})
_CORE_COLUMNS = (
    "event_id",
    "kind",
    "source",
    "status",
    "stage",
    "run_id",
    "parent_run_id",
    "ticket",
    "repo",
    "scope_uri",
    "event_type",
    "anomaly_class",
    "uri",
    "summary",
    "actor",
    "schema",
    "log_type",
    "causation_id",
)
_METADATA_ALIASES = {
    "ticket": ("ticket", "metadata.ticket", "metadata.ticket_id", "metadata.ticket_ref", "canonical.ticket_id"),
    "repo": ("repository", "metadata.repo", "metadata.repository", "canonical.repository"),
    "scope_uri": ("scope_uri", "metadata.scope_uri", "scope", "canonical.scope_uri"),
    "event_type": ("event_type", "metadata.event_type", "log_type", "kind"),
    "anomaly_class": ("anomaly_class", "metadata.anomaly_class", "anomaly.anomaly_class"),
}
class RecordError(ValueError):
    """A JSONL line or record cannot be interpreted as a supported record."""


def _deep_get(record: Mapping[str, Any], path: str) -> Any:
    current: Any = record
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _alias_value(record: Mapping[str, Any], key: str) -> Any:
    for path in _METADATA_ALIASES[key]:
        value = _deep_get(record, path)
        if value not in (None, ""):
            return value
    return None


def record_ticket(record: Mapping[str, Any]) -> Any:
    return _alias_value(record, "ticket")


def record_repo(record: Mapping[str, Any]) -> Any:
    return _alias_value(record, "repo")


def record_time_us(record: Mapping[str, Any]) -> int | None:
    raw = _deep_get(record, "urt.at_us")
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        raw = record.get("at_us")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw):
        return int(raw)
    at = _deep_get(record, "urt.at")
    if at:
        try:
            return parse_time_us(at)
        except TimeValueError:
            return None
    return None


def normalize_record(record: Mapping[str, Any], *, strict: bool = True) -> dict[str, Any]:
    """Return a copy with derived read-only fields, preserving the input envelope."""
    if not isinstance(record, Mapping):
        raise RecordError("A record must be a JSON object")
    copied = dict(record)
    schema = str(copied.get("schema") or "")
    if strict and schema not in SUPPORTED_RECORD_SCHEMAS:
        raise RecordError(
            f"Unsupported record schema {schema!r}; expected one of {SUPPORTED_RECORD_SCHEMAS}"
        )
    at_us = record_time_us(copied)
    if at_us is not None:
        copied.setdefault("at_us", at_us)
        if "urt_at" not in copied:
            try:
                copied["urt_at"] = format_us(at_us)
            except (ValueError, OverflowError, OSError) as exc:
                raise RecordError(f"Record time is out of range: {at_us!r}") from exc
    uri = copied.get("uri")
    if isinstance(uri, Mapping):
        copied.setdefault("uri_raw", uri.get("raw"))
        copied.setdefault("uri", uri.get("raw"))
    ticket = record_ticket(copied)
    if ticket is not None:
        copied.setdefault("ticket", ticket)
    repo = record_repo(copied)
    if repo is not None:
        copied.setdefault("repo", repo)
    scope_uri = _alias_value(copied, "scope_uri")
    if scope_uri is not None:
        copied.setdefault("scope_uri", scope_uri)
    event_type = _alias_value(copied, "event_type")
    if event_type is not None:
        copied.setdefault("event_type", event_type)
    anomaly_class = _alias_value(copied, "anomaly_class")
    if anomaly_class is not None:
        copied.setdefault("anomaly_class", anomaly_class)
    summary = copied.get("summary")
    if summary is None:
        copied["summary"] = ""
    copied.setdefault("source", "")
    copied.setdefault("kind", "")
    copied.setdefault("status", "")
    copied.setdefault("stage", "")
    copied.setdefault("run_id", None)
    copied.setdefault("parent_run_id", None)
    copied.setdefault("event_id", "")
    copied.setdefault("causation_id", None)
    actor_val = str(copied.get("actor") or "").strip()
    if actor_val:
        copied.setdefault("actor_kind", actor_val.split(":", 1)[0] if ":" in actor_val else "unknown")
    return copied


def to_uribus_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Promote a compatible record to the UriBus v1 schema without changing fields."""
    copied = normalize_record(record)
    copied["schema"] = URIBUS_RECORD_SCHEMA
    return copied


_DEFAULT_STATE_ALIASES: dict[str, str] = {
    "cancelled": "canceled",
    "completed": "done",
    "closed": "done",
    "active": "in_progress",
    "in-progress": "in_progress",
    "pending": "open",
}
_CANONICAL_STATES = frozenset({"open", "in_progress", "blocked", "review", "done", "canceled", "unknown"})


def upcast_record(
    record: Mapping[str, Any],
    *,
    field_aliases: Mapping[str, str] | None = None,
    state_aliases: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Losslessly upcast any heterogeneous record/ticket payload with preserved_extensions and drift_fields."""
    if not isinstance(record, Mapping):
        raise RecordError("A record must be a JSON object")
    working = dict(record)
    if isinstance(working.get("api_body"), Mapping):
        for k, v in working["api_body"].items():
            working.setdefault(str(k), v)

    aliases = dict(field_aliases or {})
    mapped: dict[str, Any] = {}
    for k, v in working.items():
        canon = aliases.get(str(k), str(k))
        if canon not in mapped or mapped[canon] in (None, "", []):
            mapped[canon] = v

    normalized = normalize_record(mapped, strict=False)
    drift_fields: list[str] = []
    merged_states = dict(_DEFAULT_STATE_ALIASES)
    if state_aliases:
        merged_states.update({str(k).casefold(): str(v) for k, v in state_aliases.items()})

    raw_state = str(mapped.get("state") or normalized.get("status") or "").strip()
    if raw_state:
        canon_state = merged_states.get(raw_state.casefold(), raw_state.casefold())
        if canon_state not in _CANONICAL_STATES:
            drift_fields.append(f"state:{raw_state}")
            canon_state = "unknown"
        normalized["canonical_state"] = canon_state

    if not normalized.get("scope_uri") and normalized.get("repo") and "/" in str(normalized["repo"]):
        owner, name = str(normalized["repo"]).split("/", 1)
        normalized["scope_uri"] = f"scope://github/{owner.lower()}/{name.lower()}"

    known = set(_CORE_COLUMNS) | {
        "urt", "urt_at", "at_us", "inputs", "outputs", "metadata", "custody",
        "owner_principal", "sensitivity", "repository", "actor_kind", "dsl",
        "canonical", "anomaly", "api_body", "state", "uri_raw",
    }
    preserved = {
        k: v for k, v in working.items()
        if k not in known and aliases.get(k, k) not in known
    }
    if preserved:
        drift_fields.extend(f"ext:{k}" for k in sorted(preserved))
    normalized["preserved_extensions"] = preserved
    normalized["drift_fields"] = drift_fields
    return normalized


def expand_record_paths(paths: Iterable[str | Path]) -> list[Path]:
    """Expand files, directories and glob expressions into a stable path list."""
    expanded: list[Path] = []
    for item in paths:
        raw = str(item)
        candidate = Path(raw).expanduser()
        if candidate.is_dir():
            expanded.extend(sorted(candidate.glob("*.jsonl")))
        elif candidate.is_file():
            expanded.append(candidate)
        elif any(ch in raw for ch in "*?["):
            matches = sorted(Path(match) for match in glob.glob(str(candidate), recursive=True))
            expanded.extend(path for path in matches if path.is_file())
        else:
            raise RecordError(f"Record path does not exist: {raw}")
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in expanded:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def iter_jsonl(
    path: Path,
    *,
    strict: bool = True,
    parse_float: Callable[[str], Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield normalized records; a tolerant reader skips a still unfinished last line."""
    with path.open("rb") as stream:
        for lineno, line in enumerate(stream, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                raw = json.loads(stripped.decode("utf-8"), parse_float=parse_float)
            except ValueError as exc:
                if not strict and not line.endswith(b"\n"):
                    return
                raise RecordError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
            try:
                yield normalize_record(raw, strict=strict)
            except RecordError as exc:
                raise RecordError(f"{path}:{lineno}: {exc}") from exc


def read_jsonl(
    path: Path,
    *,
    strict: bool = True,
    parse_float: Callable[[str], Any] | None = None,
) -> list[dict[str, Any]]:
    return list(iter_jsonl(path, strict=strict, parse_float=parse_float))


def read_records(
    paths: Iterable[str | Path],
    *,
    strict: bool = True,
    parse_float: Callable[[str], Any] | None = None,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in expand_record_paths(paths):
        records.extend(iter_jsonl(path, strict=strict, parse_float=parse_float))
    return records


def write_jsonl(
    path: Path,
    records: Iterable[Mapping[str, Any]],
    *,
    append: bool = True,
    schema: str = URIBUS_RECORD_SCHEMA,
) -> int:
    """Append or replace a JSONL stream, writing one normalized record per line.

    Every record is validated and encoded before the file is opened, so a
    rejected record cannot truncate the stream or leave a partial batch.
    """
    lines: list[bytes] = []
    for record in records:
        if schema == URIBUS_RECORD_SCHEMA:
            normalized = to_uribus_record(record)
        else:
            normalized = normalize_record(record)
            normalized["schema"] = schema
        lines.append(json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = b"".join(lines)
    if not append:
        target.write_bytes(payload)
        return len(lines)
    with target.open("a+b") as stream:
        if payload and stream.seek(0, 2):
            stream.seek(-1, 2)
            if stream.read(1) != b"\n":
                payload = b"\n" + payload
        stream.write(payload)
    return len(lines)


def record_index(records: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, list[str]]]:
    """Build deterministic run and causation indexes keyed by event id."""
    by_run: dict[str, list[str]] = OrderedDict()
    by_causation: dict[str, list[str]] = OrderedDict()
    for record in records:
        event_id = str(record.get("event_id") or "")
        if not event_id:
            continue
        run_id = record.get("run_id")
        if run_id not in (None, ""):
            by_run.setdefault(str(run_id), []).append(event_id)
        causation = record.get("causation_id")
        if causation not in (None, ""):
            by_causation.setdefault(str(causation), []).append(event_id)
    return {"by_run": dict(by_run), "by_causation": dict(by_causation)}


def group_by_run(records: Iterable[Mapping[str, Any]]) -> "OrderedDict[str, list[dict[str, Any]]]":
    grouped: "OrderedDict[str, list[dict[str, Any]]]" = OrderedDict()
    for record in records:
        key = str(record.get("run_id") or "(no run)")
        grouped.setdefault(key, []).append(dict(record))
    return grouped


def record_field(record: Mapping[str, Any], name: str) -> Any:
    """Resolve a core, time, or dotted field from a normalized record."""
    key = name.strip()
    lowered = key.lower()
    if lowered in _TIME_FIELDS:
        return record.get("urt_at") or format_us(record.get("at_us"))
    if lowered in _CORE_COLUMNS:
        if lowered == "uri":
            return record.get("uri") if isinstance(record.get("uri"), str) else record.get("uri_raw")
        return record.get(lowered)
    value = _deep_get(record, key)
    if value is None and key.startswith("metadata."):
        value = _deep_get(record, key)
    return value


def filter_records(
    records: Iterable[Mapping[str, Any]],
    *,
    since: Any = None,
    until: Any = None,
    run_id: str | None = None,
    kind: str | Sequence[str] | None = None,
    status: str | Sequence[str] | None = None,
    stage: str | None = None,
    source: str | None = None,
    ticket: str | None = None,
    repo: str | None = None,
    text: str | None = None,
    now: int | None = None,
) -> list[dict[str, Any]]:
    """Apply the documented reader filters in one pass."""
    since_us = parse_time_us(since, now=now) if since not in (None, "") else None
    until_us = parse_time_us(until, now=now) if until not in (None, "") else None
    kinds = {kind} if isinstance(kind, str) else set(kind or ())
    statuses = {status} if isinstance(status, str) else set(status or ())
    needle = (text or "").strip().lower()
    selected: list[dict[str, Any]] = []
    for raw in records:
        record = normalize_record(raw, strict=False)
        at_us = record_time_us(record)
        if since_us is not None and (at_us is None or at_us < since_us):
            continue
        if until_us is not None and (at_us is None or at_us > until_us):
            continue
        if run_id and str(record.get("run_id") or "") != run_id:
            continue
        if kinds and str(record.get("kind") or "") not in kinds:
            continue
        if statuses and str(record.get("status") or "") not in statuses:
            continue
        if stage and str(record.get("stage") or "") != stage:
            continue
        if source and str(record.get("source") or "") != source:
            continue
        if ticket and str(record_ticket(record) or "") != ticket:
            continue
        if repo and str(record_repo(record) or "") != repo:
            continue
        if needle and needle not in json.dumps(record, ensure_ascii=False).lower():
            continue
        selected.append(record)
    return selected


from .hil import (  # noqa: E402,F401
    CANONICAL_ACTOR_RE,
    HIL_STAGES,
    HIL_STATUSES,
    HIL_TIMELINE_SCHEMA,
    build_hil_record,
    hil_actor_timeline,
)
