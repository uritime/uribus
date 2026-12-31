# SPDX-License-Identifier: Apache-2.0
"""Read-only Booking Bridge projection for a synthetic Fabless outbox.

Give each isolated FBB-09 ledger its own stable stream ID. Build records from
Offers.pending() and retain the complete ordered JSONL stream for replay.
The producer owns its transaction, acknowledgement and calendar readback.
These observations do not authenticate a producer or grant write authority.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Mapping

from .record_builder import build_record
from .records import LEGACY_RECORD_SCHEMA, URIBUS_RECORD_SCHEMA, normalize_record

_SCHEMA = "uritime.uribus.booking-event/v1"
_LINKS = ("request_id", "offer_id", "booking_id")
_FIELDS = frozenset((*_LINKS, "sequence", "status", "payment"))
_STREAM = re.compile(r"[0-9a-f]{32}")
_KEY = re.compile(r"DEMO-[0-9a-f]{32}")
_OFFER = re.compile(r"DEMO-[A-Za-z0-9_-]{1,48}")
_REF = re.compile(r"[0-9a-f]{64}")

# The outbox records the resulting state, not the action that caused it.
_HELD = ("SLOT_HELD", "NONE")
_CONFIRMED = ("PROVIDER_CONFIRMED", "NONE")
_PENDING = ("PAYMENT_PENDING", "PENDING")
_PAID = ("PAYMENT_CONFIRMED", "PAID")
_BOOKED = ("BOOKED", "NONE")
_PREPAID = ("BOOKED", "PAID")
_CANCEL = ("CANCEL_PENDING", "NONE")
_CANCEL_PAID = ("CANCEL_PENDING", "PAID")
_CANCELLED = ("CANCELLED", "NONE")
_EXPIRED = ("EXPIRED", "NONE")
_FAILED = ("DECLINED", "FAILED")
_UNKNOWN = ("PAYMENT_RECONCILE", "UNKNOWN")
_RECONCILE = ("PAYMENT_RECONCILE", "PAID")
_REFUNDED = ("REFUNDED", "REFUNDED")
_NEXT = {
    None: {_HELD},
    _HELD: {_CONFIRMED, _PENDING, _CANCELLED, _EXPIRED},
    _CONFIRMED: {_BOOKED, _CANCELLED, _EXPIRED},
    _PENDING: {_PAID, _FAILED, _UNKNOWN},
    _PAID: {_PREPAID, _RECONCILE},
    _BOOKED: {_CANCEL},
    _PREPAID: {_CANCEL_PAID},
    _CANCEL: {_CANCELLED},
    _CANCEL_PAID: {_RECONCILE},
    _UNKNOWN: {_FAILED, _RECONCILE},
    _FAILED: {_RECONCILE},
    _CANCELLED: {_RECONCILE},
    _EXPIRED: {_RECONCILE},
    _RECONCILE: {_REFUNDED},
    _REFUNDED: set(),
}


class BookingEventError(ValueError):
    """The event cannot be accepted into this replay."""


def _matches(pattern: re.Pattern[str], value: Any) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _scope(stream_id: str) -> str:
    if not _matches(_STREAM, stream_id):
        raise BookingEventError("expected a 32-digit lowercase hexadecimal stream ID")
    return f"scope://fabless/booking/{stream_id}"


def _validate(row: Mapping[str, Any]) -> None:
    if not isinstance(row, Mapping) or row.keys() != _FIELDS:
        raise BookingEventError("unexpected outbox fields")
    if type(row["sequence"]) is not int or not 1 <= row["sequence"] < 2**63:
        raise BookingEventError("invalid outbox sequence")
    status, payment = row["status"], row["payment"]
    if type(status) is not str or type(payment) is not str or (status, payment) not in _NEXT:
        raise BookingEventError("invalid booking outcome")


def _record(event: dict[str, Any], scope: str, at_us: int, schema: str) -> dict[str, Any]:
    # The shared time formatter converts microseconds to floating-point seconds.
    if type(at_us) is not int or not 0 <= at_us < 253402300800000000 or (
        float(at_us) / 1_000_000 >= 253402300800
    ):
        raise BookingEventError("invalid observation time")
    event_id = "booking-" + _digest(f"{scope}:{event['sequence']}")
    return build_record(
        kind="log", uri=scope, source="fabless.booking", actor="service:booking-bridge",
        status=event["status"].lower(), log_type="booking.state", at_us=at_us,
        event_id=event_id, run_id=event["booking_id"], summary="Booking state observed",
        metadata={"schema": _SCHEMA, "scope_uri": scope, "booking": event,
                  "production_gate": "HOLD", "execution_authority": False},
        schema=schema,
    )


def build_booking_event(row: Mapping[str, Any], *, stream_id: str, at_us: int) -> dict[str, Any]:
    """Project one fixture row. Never copy a raw short code, message or identity."""
    scope = _scope(stream_id)
    _validate(row)
    if not _matches(_KEY, row["request_id"]) or not _matches(_OFFER, row["offer_id"]):
        raise BookingEventError("invalid synthetic request or offer")
    # FBB-09 computes the booking key from the lab's prefixed offer ID.
    expected = "DEMO-" + _digest("booking:" + row["offer_id"])[:32]
    if not _matches(_KEY, row["booking_id"]) or row["booking_id"] != expected:
        raise BookingEventError("booking does not match the offer")
    event = dict(row)
    for key in _LINKS:
        event[key] = _digest(f"{scope}:{key}:{row[key]}")
    return _record(event, scope, at_us, URIBUS_RECORD_SCHEMA)


class BookingProjection:
    """Replay one complete ledger from sequence 1. Reject before changing state."""

    def __init__(self, stream_id: str) -> None:
        self._scope = _scope(stream_id)
        self._seen: list[dict[str, Any]] = []
        self._bindings: dict[tuple[str, str], str] = {}
        self._latest: dict[str, dict[str, Any]] = {}

    @property
    def position(self) -> int:
        return len(self._seen)

    def outcomes(self) -> list[dict[str, Any]]:
        """Latest correlated result per booking, in first-seen order."""
        return [dict(row) for row in self._latest.values()]

    def apply(self, record: Mapping[str, Any]) -> str:
        """Accept a native or URTLog v2 record. Re-delivery time may differ."""
        try:
            if record["metadata"]["execution_authority"] is not False:
                raise BookingEventError("booking events are observation only")
            event = record["metadata"]["booking"]
            schema = record["schema"]
            at_us = record["urt"]["at_us"]
        except (KeyError, TypeError):
            raise BookingEventError("missing booking envelope") from None
        _validate(event)
        if not all(_matches(_REF, event[key]) for key in _LINKS):
            raise BookingEventError("invalid correlation fields")
        if schema not in (URIBUS_RECORD_SCHEMA, LEGACY_RECORD_SCHEMA):
            raise BookingEventError("unknown booking envelope")
        row = dict(event)
        expected = _record(row, self._scope, at_us, schema)
        if record != expected and record != normalize_record(expected):
            raise BookingEventError("inconsistent booking envelope")

        position = row["sequence"]
        if position <= self.position:
            if row != self._seen[position - 1]:
                raise BookingEventError("outbox sequence conflict")
            return "duplicate"
        if position != self.position + 1:
            raise BookingEventError("outbox sequence gap")

        booking = row["booking_id"]
        previous = self._latest.get(booking)
        for key in ("request_id", "offer_id"):
            if self._bindings.get((key, row[key]), booking) != booking or (
                previous is not None and previous[key] != row[key]
            ):
                raise BookingEventError("changed booking correlation")
        before = (previous["status"], previous["payment"]) if previous else None
        if (row["status"], row["payment"]) not in _NEXT[before]:
            raise BookingEventError("unexpected booking transition")
        for key in ("request_id", "offer_id"):
            self._bindings[key, row[key]] = booking
        self._latest[booking] = row
        self._seen.append(row)
        return "applied"
