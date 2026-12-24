"""Enterprise and I/O event normalization with secret blocking and replay guard (UB-03)."""
from __future__ import annotations

import copy
import hashlib
import re
from typing import Any

SCHEMA = "uritime.uribus.enterprise-event/v1"
SUPPORTED_CHANNELS = frozenset({"erp_crm", "mqtt", "http", "stt_ocr", "ble_usb", "file", "device"})
_SECRET_KEY_RE = re.compile(r"(?:secret|token|password|api_?key|authorization|cookie|private_?key)", re.IGNORECASE)
_SECRET_VAL_RE = re.compile(r"(?:bearer\s+\S+|[?&](?:token|key|password|sig)=|sk-[A-Za-z0-9]{12,}|https?://[^/\s]+@)", re.IGNORECASE)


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
    idem_key = raw.get("idempotency_key")
    if not isinstance(idem_key, str) or not idem_key.strip():
        idem_key = hashlib.sha256(f"{raw['scope']}|{raw['event_id']}|{raw['urn']}".encode("utf-8")).hexdigest()
    return {
        "schema": SCHEMA,
        "event_id": raw["event_id"],
        "channel": channel,
        "source": raw["source"],
        "uri": raw["uri"],
        "urn": raw["urn"],
        "urt": raw["urt"],
        "scope": raw["scope"],
        "idempotency_key": idem_key,
        "metadata": copy.deepcopy(raw.get("metadata", {})),
        "secrets_checked": True,
    }


class EventReplayGuard:
    """Ensure replaying an identical enterprise event never duplicates downstream effects."""

    def __init__(self) -> None:
        self._seen: dict[str, dict[str, Any]] = {}

    def accept(self, raw_event: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        event = normalize_enterprise_event(raw_event)
        key = f"{event['scope']}::{event['idempotency_key']}"
        if key in self._seen:
            return copy.deepcopy(self._seen[key]), True
        self._seen[key] = copy.deepcopy(event)
        return event, False
