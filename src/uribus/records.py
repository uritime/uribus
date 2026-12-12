"""Append-only JSONL record streams shared by URI Bus producers and readers.

The reader accepts both the original URTLog v2 envelope and the UriBus v1
envelope. The writer emits UriBus v1 by default while keeping every field of
the input record, so an existing producer can keep writing v2 until it adopts
the new schema explicitly.
"""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

URIBUS_RECORD_SCHEMA = "uritime.uribus.record/v1"
LEGACY_RECORD_SCHEMA = "uritime.urtlog.record/v2"
SUPPORTED_RECORD_SCHEMAS = (URIBUS_RECORD_SCHEMA, LEGACY_RECORD_SCHEMA)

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
    "uri",
    "summary",
    "actor",
    "schema",
    "log_type",
    "causation_id",
)
_METADATA_ALIASES = {
    "ticket": ("metadata.ticket", "metadata.ticket_id", "metadata.ticket_ref"),
    "repo": ("repository", "metadata.repo", "metadata.repository"),
}
_INTERVAL_UNITS = {
    "second": 1_000_000,
    "seconds": 1_000_000,
    "sec": 1_000_000,
    "minute": 60 * 1_000_000,
    "minutes": 60 * 1_000_000,
    "min": 60 * 1_000_000,
    "hour": 3600 * 1_000_000,
    "hours": 3600 * 1_000_000,
    "day": 86400 * 1_000_000,
    "days": 86400 * 1_000_000,
    "week": 7 * 86400 * 1_000_000,
    "weeks": 7 * 86400 * 1_000_000,
}
_INTERVAL_RE = re.compile(
    r"^\s*now\(\)\s*(?:-\s*interval\s+(\d+)\s+([A-Za-z]+))?\s*$",
    re.IGNORECASE,
)


class RecordError(ValueError):
    """A JSONL line or record cannot be interpreted as a supported record."""


def now_us() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1_000_000)


def format_us(ts_us: int | float | None) -> str | None:
    if ts_us is None:
        return None
    dt = datetime.fromtimestamp(float(ts_us) / 1_000_000, tz=timezone.utc)
    if dt.microsecond:
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%f").rstrip("0") + "Z"
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time_us(value: Any, *, now: int | None = None) -> int:
    """Parse a time literal or ``now() - interval N unit`` sugar to microseconds."""
    if isinstance(value, bool):
        raise RecordError(f"Unsupported boolean time value: {value!r}")
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return int(dt.astimezone(timezone.utc).timestamp() * 1_000_000)
    text = str(value or "").strip()
    match = _INTERVAL_RE.match(text)
    if match:
        base = now_us() if now is None else int(now)
        amount = int(match.group(1) or 0)
        unit = (match.group(2) or "second").lower()
        delta = _INTERVAL_UNITS.get(unit)
        if delta is None:
            raise RecordError(f"Unsupported interval unit: {unit!r}")
        return base - amount * delta
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RecordError(f"Unsupported time value: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.astimezone(timezone.utc).timestamp() * 1_000_000)


def _deep_get(record: Mapping[str, Any], path: str) -> Any:
    current: Any = record
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def record_ticket(record: Mapping[str, Any]) -> Any:
    for path in _METADATA_ALIASES["ticket"]:
        value = _deep_get(record, path)
        if value not in (None, ""):
            return value
    return None


def record_repo(record: Mapping[str, Any]) -> Any:
    for path in _METADATA_ALIASES["repo"]:
        value = _deep_get(record, path)
        if value not in (None, ""):
            return value
    return None


def record_time_us(record: Mapping[str, Any]) -> int | None:
    raw = _deep_get(record, "urt.at_us")
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        raw = record.get("at_us")
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return int(raw)
    at = _deep_get(record, "urt.at")
    if at:
        try:
            return parse_time_us(at)
        except RecordError:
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
        copied.setdefault("urt_at", format_us(at_us))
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
    return copied


def to_uribus_record(record: Mapping[str, Any]) -> dict[str, Any]:
    """Promote a compatible record to the UriBus v1 schema without changing fields."""
    copied = normalize_record(record)
    copied["schema"] = URIBUS_RECORD_SCHEMA
    return copied


def expand_record_paths(paths: Iterable[str | Path]) -> list[Path]:
    """Expand files, directories and glob expressions into a stable path list."""
    expanded: list[Path] = []
    for item in paths:
        raw = str(item)
        candidate = Path(raw).expanduser()
        if any(ch in raw for ch in "*?["):
            matches = sorted(Path().glob(raw)) if not candidate.is_absolute() else sorted(
                path for path in candidate.parent.glob(candidate.name)
            )
            expanded.extend(p for p in matches if p.is_file())
        elif candidate.is_dir():
            expanded.extend(sorted(candidate.glob("*.jsonl")))
        elif candidate.is_file():
            expanded.append(candidate)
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


def iter_jsonl(path: Path, *, strict: bool = True) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as stream:
        for lineno, line in enumerate(stream, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                raw = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise RecordError(f"{path}:{lineno}: invalid JSON: {exc}") from exc
            try:
                yield normalize_record(raw, strict=strict)
            except RecordError as exc:
                raise RecordError(f"{path}:{lineno}: {exc}") from exc


def read_jsonl(path: Path, *, strict: bool = True) -> list[dict[str, Any]]:
    return list(iter_jsonl(path, strict=strict))


def read_records(paths: Iterable[str | Path], *, strict: bool = True) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in expand_record_paths(paths):
        records.extend(iter_jsonl(path, strict=strict))
    return records


def write_jsonl(
    path: Path,
    records: Iterable[Mapping[str, Any]],
    *,
    append: bool = True,
    schema: str = URIBUS_RECORD_SCHEMA,
) -> int:
    """Append or replace a JSONL stream, writing one normalized record per line."""
    target = path.expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if append and target.exists() else "w"
    count = 0
    with target.open(mode, encoding="utf-8") as stream:
        for record in records:
            if schema == URIBUS_RECORD_SCHEMA:
                normalized = to_uribus_record(record)
            else:
                normalized = normalize_record(record)
                normalized["schema"] = schema
            stream.write(
                json.dumps(normalized, ensure_ascii=False, separators=(",", ":")) + "\n"
            )
            count += 1
    return count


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
