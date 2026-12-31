# SPDX-License-Identifier: Apache-2.0
"""Synthetic FBB-09 outbox, projection and restart checks."""
from __future__ import annotations

import hashlib
import json

import pytest

from uribus.booking import BookingEventError, BookingProjection, build_booking_event
from uribus.query import query_paths
from uribus.records import LEGACY_RECORD_SCHEMA, URIBUS_RECORD_SCHEMA, read_jsonl, write_jsonl

STREAM = "abc12345" * 4
AT = 1_798_800_000_000_000


def key(text):
    return "DEMO-" + hashlib.sha256(text.encode()).hexdigest()[:32]


def source(seq=1, status="SLOT_HELD", payment="NONE", *, request="F17", offer="O1"):
    return dict(sequence=seq, request_id=key(request), offer_id="DEMO-" + offer,
                booking_id=key("booking:DEMO-" + offer), status=status, payment=payment)


def event(*args, **kwargs):
    return build_booking_event(source(*args, **kwargs), stream_id=STREAM, at_us=AT)


def test_closed_refs_and_stable_stream_identity():
    row = source(offer="do_not_copy_this_label")
    original = dict(row)
    record = build_booking_event(row, stream_id=STREAM, at_us=AT)
    assert row == original
    assert record["metadata"]["execution_authority"] is False
    assert record["metadata"]["production_gate"] == "HOLD"
    payload = record["metadata"]["booking"]
    for field in ("request_id", "offer_id", "booking_id"):
        assert row[field] not in json.dumps(record)
        assert len(payload[field]) == 64
    later = build_booking_event(row, stream_id=STREAM, at_us=AT + 10)
    assert later["event_id"] == record["event_id"]
    other = build_booking_event(row, stream_id="b" * 32, at_us=AT)
    assert other["event_id"] != record["event_id"]
    assert other["metadata"]["booking"]["request_id"] != payload["request_id"]
    view = BookingProjection(STREAM)
    assert view.apply(record) == "applied"
    assert view.apply(later) == "duplicate"
    with pytest.raises(BookingEventError):
        view.apply(other)
    assert view.position == 1


@pytest.mark.parametrize("schema", [URIBUS_RECORD_SCHEMA, LEGACY_RECORD_SCHEMA])
def test_restart_query_and_retries(tmp_path, schema):
    path = tmp_path / "synthetic.jsonl"
    rows = [event(), event(2, "PROVIDER_CONFIRMED"), event(3, "BOOKED"),
            event(4, "CANCEL_PENDING"), event(5, "CANCELLED")]
    write_jsonl(path, rows[:3], schema=schema)
    write_jsonl(path, [rows[1], *rows[3:]], schema=schema)
    result = query_paths([path], "select event_id, metadata.booking.status from records")
    assert len(result.rows) == 6
    for _ in range(2):
        view = BookingProjection(STREAM)
        for record in read_jsonl(path):
            view.apply(record)
        assert view.position == 5
        assert view.outcomes() == [rows[-1]["metadata"]["booking"]]
        assert view.apply(rows[2]) == "duplicate"
        assert view.outcomes()[0]["status"] == "CANCELLED"


@pytest.mark.parametrize("updates", [
    {"sequence": True}, {"sequence": 0}, {"sequence": 2**63}, {"sequence": "1"},
    {"customer": "private-fixture"}, {"summary": "private-fixture"}, {"execution_authority": True},
    {"request_id": "DEMO-R1"}, {"offer_id": "private-fixture"}, {"offer_id": "DEMO-O2"},
    {"booking_id": key("another")}, {"payment": False}, {"status": []},
    {"status": "NOT_BOOKED"}, {"payment": "PAID"}, {"status": "PAYMENT_PENDING"},
])
def test_refuse_extra_fields_invalid_types_and_unbound_identifiers(updates):
    with pytest.raises(BookingEventError) as err:
        build_booking_event(source() | updates, stream_id=STREAM, at_us=AT)
    assert "private-fixture" not in str(err.value)


@pytest.mark.parametrize("field,value", [
    ("stream_id", "private-fixture"), ("at_us", False), ("at_us", -1),
    ("at_us", 253402300800000000), ("at_us", 253402300799999999),
])
def test_input_limits(field, value):
    with pytest.raises(BookingEventError):
        build_booking_event(source(), **({"stream_id": STREAM, "at_us": AT} | {field: value}))


@pytest.mark.parametrize("field,value", [
    ("schema", "unexpected"), ("status", "booked"), ("actor", "other"),
    ("summary", "private-fixture"), ("event_id", "different"), ("run_id", "different"),
    ("metadata", None), ("urt", {}), ("extra", True),
])
def test_envelope_changes_are_refused(field, value):
    view = BookingProjection(STREAM)
    with pytest.raises(BookingEventError):
        view.apply(event() | {field: value})
    assert view.position == 0


def test_a_rejected_step_never_advances_or_poisons_the_cursor():
    view = BookingProjection(STREAM)
    held = event()
    view.apply(held)
    before = view.outcomes()
    for bad in [
        event(3, "BOOKED"), event(2, "BOOKED"), event(2, "PAYMENT_CONFIRMED", "PAID"),
        event(1, "EXPIRED"), event(2, request="F18"), event(2, offer="O2"),
        event(2, "PROVIDER_CONFIRMED", request="F19"), event(2, "REFUNDED", "REFUNDED"),
    ]:
        with pytest.raises(BookingEventError):
            view.apply(bad)
        assert view.outcomes() == before and view.position == 1
    assert view.apply(event(2, "PROVIDER_CONFIRMED")) == "applied"
    assert view.apply(event(3, "BOOKED")) == "applied"


def test_interleaved_bookings_and_isolation_from_caller_mutation():
    view = BookingProjection(STREAM)
    first = event()
    view.apply(first)
    first["metadata"]["booking"]["status"] = "BOOKED"
    view.outcomes()[0]["status"] = "BOOKED"
    assert view.outcomes()[0]["status"] == "SLOT_HELD"
    assert view.apply(event(2, request="F18", offer="O2")) == "applied"
    view.apply(event(3, "EXPIRED"))
    view.apply(event(4, "CANCELLED", request="F18", offer="O2"))
    assert [r["status"] for r in view.outcomes()] == ["EXPIRED", "CANCELLED"]


@pytest.mark.parametrize("outcomes", [
    [("PAYMENT_PENDING", "PENDING"), ("PAYMENT_CONFIRMED", "PAID"), ("BOOKED", "PAID"),
     ("CANCEL_PENDING", "PAID"), ("PAYMENT_RECONCILE", "PAID"), ("REFUNDED", "REFUNDED")],
    [("PAYMENT_PENDING", "PENDING"), ("PAYMENT_RECONCILE", "UNKNOWN"),
     ("DECLINED", "FAILED"), ("PAYMENT_RECONCILE", "PAID"), ("REFUNDED", "REFUNDED")],
    [("EXPIRED", "NONE"), ("PAYMENT_RECONCILE", "PAID"), ("REFUNDED", "REFUNDED")],
])
def test_payment_paths(outcomes):
    view = BookingProjection(STREAM)
    view.apply(event())
    for i, (status, payment) in enumerate(outcomes, 2):
        assert view.apply(event(i, status, payment)) == "applied"
    assert view.outcomes()[0]["status"] == "REFUNDED"
    with pytest.raises(BookingEventError):
        view.apply(event(view.position + 1, "BOOKED", "PAID"))


@pytest.mark.parametrize("value", [True, 0, None])
def test_execution_authority_is_always_explicitly_false(value):
    record = event()
    record["metadata"]["execution_authority"] = value
    with pytest.raises(BookingEventError):
        BookingProjection(STREAM).apply(record)
