"""UTC microsecond time helpers shared by record, query and TUI components."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MICROSECOND = timedelta(microseconds=1)

INTERVAL_UNITS = {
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


class TimeValueError(ValueError):
    """A time literal or interval expression cannot be parsed."""


def _epoch_us(dt: datetime) -> int:
    # Keep both signs exact, even when two adjacent ticks share a float.
    return (dt.astimezone(timezone.utc) - _EPOCH) // _MICROSECOND


def _as_utc(ts_us: int | float) -> datetime:
    if isinstance(ts_us, int):
        return _EPOCH + timedelta(microseconds=ts_us)
    # Retain the existing sub-microsecond rounding of fractional inputs.
    return datetime.fromtimestamp(float(ts_us) / 1_000_000, tz=timezone.utc)


def now_us() -> int:
    return _epoch_us(datetime.now(timezone.utc))


def format_us(ts_us: int | float | None) -> str | None:
    if ts_us is None:
        return None
    dt = _as_utc(ts_us)
    if dt.microsecond:
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%f").rstrip("0") + "Z"
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


format_utc_us = format_us


def time_path(ts_us: int | float) -> str:
    dt = _as_utc(ts_us)
    return dt.strftime("t/%Y/%m/%d/%H/%M/%S.") + f"{dt.microsecond:06d}"


def parse_time_us(value: Any, *, now: int | None = None) -> int:
    """Parse a time literal or ``now() - interval N unit`` sugar to microseconds."""
    if isinstance(value, bool):
        raise TimeValueError(f"Unsupported boolean time value: {value!r}")
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return _epoch_us(dt)
    text = str(value or "").strip()
    match = _INTERVAL_RE.match(text)
    if match:
        base = now_us() if now is None else int(now)
        amount = int(match.group(1) or 0)
        unit = (match.group(2) or "second").lower()
        delta = INTERVAL_UNITS.get(unit)
        if delta is None:
            raise TimeValueError(f"Unsupported interval unit: {unit!r}")
        return base - amount * delta
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise TimeValueError(f"Unsupported time value: {value!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return _epoch_us(dt)
