"""Enterprise and I/O event normalization with secret blocking and replay guard (UB-03).

An accepted event is an ordinary URI Bus record. Write it with ``records.write_jsonl``;
this module adds no bus, store or cursor, and it never controls a device.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Mapping

from .record_builder import build_record

SCHEMA = "uritime.uribus.enterprise-event/v2"
_IDENTITY = ("scope", "source", "event_id")
SUPPORTED_CHANNELS = frozenset({"erp_crm", "mqtt", "http", "stt_ocr", "ble_usb", "file", "device"})
_SECRET_KEY_RE = re.compile(r"(?:secret|token|password|api_?key|authorization|cookie|private_?key)", re.IGNORECASE)
_SECRET_VAL_RE = re.compile(r"(?:bearer\s+\S+|[?&](?:token|key|password|sig)=|sk-[A-Za-z0-9]{12,}|https?://[^/\s]+@)", re.IGNORECASE)


class EnterpriseEventConflict(ValueError):
    """The same producer event arrived with other content, or a correction does not fit."""


def _sha256(value: Any) -> str:
    try:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except TypeError:
        raise ValueError("event must contain only JSON values") from None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def enterprise_event_id(scope: str, source: str, event_id: str) -> str:
    """Two producers may use the same number, so the source is a part of the identity."""
    return f"enterprise-{_sha256([scope, source, event_id])}"


def _scan_no_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str) and _SECRET_KEY_RE.search(k):
                raise ValueError(f"secret-bearing field forbidden at {path}.{k}")
            _scan_no_secrets(v, f"{path}.{k}")
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_no_secrets(item, f"{path}[{idx}]")
    elif isinstance(value, str) and _SECRET_VAL_RE.search(value):
        raise ValueError(f"secret-like value forbidden at {path}")


def normalize_enterprise_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize an enterprise or I/O adapter event into one canonical secret-free envelope."""
    if not isinstance(raw, dict):
        raise ValueError("event must be a dict")
    _scan_no_secrets(raw)
    channel = raw.get("channel")
    if channel not in SUPPORTED_CHANNELS:
        raise ValueError(f"unsupported channel {channel!r}; expected one of {sorted(SUPPORTED_CHANNELS)}")
    for field in ("event_id", "source", "uri", "urn", "urt", "scope"):
        val = raw.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"{field} must be a non-empty string")
    if "://" not in raw["uri"]:
        raise ValueError("uri must include a scheme")
    if not raw["urn"].startswith("urn:"):
        raise ValueError("urn must start with 'urn:'")
    if not raw["urt"].startswith("urt:v1:"):
        raise ValueError("urt must start with 'urt:v1:'")
    corrects = raw.get("corrects")
    if corrects is not None and (not isinstance(corrects, str) or not corrects.strip() or corrects == raw["event_id"]):
        raise ValueError("corrects must name another event of the same source")
    metadata = raw.get("metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be a dict")
    unknown = set(raw) - {"channel", "event_id", "source", "uri", "urn", "urt", "scope", "corrects", "metadata"}
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(sorted(map(str, unknown)))}")
    event = {
        "schema": SCHEMA,
        "event_id": raw["event_id"],
        "channel": channel,
        "source": raw["source"],
        "uri": raw["uri"],
        "urn": raw["urn"],
        "urt": raw["urt"],
        "scope": raw["scope"],
        "corrects": corrects,
        "metadata": copy.deepcopy(metadata),
        "secrets_checked": True,
    }
    return {**event, "idempotency_key": enterprise_event_id(*(event[name] for name in _IDENTITY)), "digest": _sha256(event)}


def build_enterprise_record(raw: dict[str, Any], *, actor: str, at_us: int | None = None) -> dict[str, Any]:
    """Build a native record for the existing URI Bus stream. ``actor`` is the adapter that received the event."""
    event = normalize_enterprise_event(raw)
    return build_record(
        kind="log", uri=event["uri"], source="uribus.enterprise", actor=actor, at_us=at_us,
        log_type=f"enterprise.{event['channel']}.received", event_id=event["idempotency_key"],
        summary=f"{event['channel']} {event['event_id']}",
        metadata={"scope_uri": event["scope"], "enterprise_event": event},
    )


class EventReplayGuard:
    """Tell a new event from a repeated, changed or corrected one.

    The state is in memory. After a restart pass the written stream to :meth:`restore`.
    """

    def __init__(self) -> None:
        self._seen: dict[str, dict[str, Any]] = {}

    def accept(self, raw_event: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Return the event and whether it is a replay. Raise :class:`EnterpriseEventConflict` for changed content."""
        event = normalize_enterprise_event(raw_event)
        known = self._seen.get(event["idempotency_key"])
        if known is not None:
            if known["digest"] != event["digest"]:
                raise EnterpriseEventConflict("the event was already accepted with other content; send a correction")
            return copy.deepcopy(known), True
        if event["corrects"] is not None:
            target = enterprise_event_id(event["scope"], event["source"], event["corrects"])
            if target not in self._seen:
                raise EnterpriseEventConflict("the corrected event is not known")
        self._seen[event["idempotency_key"]] = copy.deepcopy(event)
        return event, False

    def restore(self, records: Any) -> int:
        """Rebuild the state from records in stream order and return the number of accepted events.

        Other records are ignored. A changed or damaged event raises an error, because continuing could repeat an effect.
        """
        accepted = 0
        for record in records:
            metadata = record.get("metadata") if isinstance(record, Mapping) else None
            stored = metadata.get("enterprise_event") if isinstance(metadata, Mapping) else None
            if stored is None:
                continue
            derived = ("schema", "secrets_checked", "idempotency_key", "digest")
            raw = {k: v for k, v in stored.items() if k not in derived} if isinstance(stored, Mapping) else stored
            if normalize_enterprise_event(raw) != stored or record.get("event_id") != stored["idempotency_key"]:
                raise EnterpriseEventConflict("a stored event does not match its digest")
            accepted += not self.accept(raw)[1]
        return accepted


__all__ = [
    "EnterpriseEventConflict",
    "EventReplayGuard",
    "SCHEMA",
    "SUPPORTED_CHANNELS",
    "build_enterprise_record",
    "enterprise_event_id",
    "normalize_enterprise_event",
]
