"""Tests for enterprise/IO event normalization, secret blocking, and replay guard (UB-03)."""
from __future__ import annotations

import pytest

from uribus.enterprise_events import (
    SUPPORTED_CHANNELS,
    EnterpriseEventConflict,
    EventReplayGuard,
    build_enterprise_record,
    normalize_enterprise_event,
)
from uribus.records import read_records, write_jsonl


def _event(channel: str, idx: int = 1) -> dict:
    return {
        "event_id": f"evt-{channel}-{idx}",
        "channel": channel,
        "source": f"adapter:{channel}",
        "uri": f"proc://uribus/{channel}/ingest/v1",
        "urn": f"urn:uribus:{channel}:item:{idx}",
        "urt": "urt:v1:instant:2026-12-24T09:00:00Z",
        "scope": "tenant:acme",
        "metadata": {"ok": True},
    }


def test_all_seven_channels_normalize_and_replay_does_not_duplicate() -> None:
    guard = EventReplayGuard()
    assert len(SUPPORTED_CHANNELS) == 7
    for ch in sorted(SUPPORTED_CHANNELS):
        first, replayed1 = guard.accept(_event(ch))
        second, replayed2 = guard.accept(_event(ch))
        assert replayed1 is False
        assert replayed2 is True
        assert first == second
        assert first["secrets_checked"] is True


@pytest.mark.parametrize(
    "bad",
    [
        {"token": "secret"},
        {"metadata": {"authorization": "Bearer abc"}},
        {"metadata": {"url": "https://example.test/api?sig=synthetic-placeholder"}},
        {"channel": "pigeon"},
        {"urn": "not-a-urn"},
        {"urt": "2026-12-24T09:00:00Z"},
        {"corrects": "evt-mqtt-1"},
        {"corrects": ""},
        {"metadata": None},
        {"metadata": {"value": float("nan")}},
        {"metadata": {"value": object()}},
        {"idempotency_key": "chosen-by-producer"},
    ],
)
def test_secret_leak_and_malformed_identities_rejected(bad: dict) -> None:
    ev = _event("mqtt")
    ev.update(bad)
    with pytest.raises(ValueError):
        normalize_enterprise_event(ev)


def test_two_producers_may_use_the_same_number() -> None:
    guard = EventReplayGuard()
    first, _ = guard.accept(_event("mqtt"))
    for change in ({"source": "adapter:other"}, {"scope": "tenant:other"}):
        event, replayed = guard.accept({**_event("mqtt"), **change})
        assert replayed is False
        assert event["idempotency_key"] != first["idempotency_key"]


@pytest.mark.parametrize("change", [
    {"metadata": {"ok": False}}, {"metadata": {"ok": 1}}, {"channel": "http"}, {"uri": "proc://uribus/other/v1"},
    {"urn": "urn:uribus:mqtt:item:2"}, {"urt": "urt:v1:instant:2026-12-24T09:00:01Z"}])
def test_changed_content_is_a_conflict_not_a_replay(change: dict) -> None:
    guard = EventReplayGuard()
    first, _ = guard.accept(_event("mqtt"))
    with pytest.raises(EnterpriseEventConflict):
        guard.accept({**_event("mqtt"), **change})
    assert guard.accept(_event("mqtt")) == (first, True)


def test_correction_is_a_new_event_that_names_the_old_one() -> None:
    guard = EventReplayGuard()
    correction = {**_event("mqtt", 2), "corrects": "evt-mqtt-1", "metadata": {"ok": False}}
    with pytest.raises(EnterpriseEventConflict):
        guard.accept(correction)
    first, _ = guard.accept(_event("mqtt"))
    with pytest.raises(EnterpriseEventConflict):
        guard.accept({**correction, "source": "adapter:other"})
    event, replayed = guard.accept(correction)
    assert (replayed, event["corrects"]) == (False, "evt-mqtt-1")
    assert guard.accept(_event("mqtt")) == (first, True)


def test_restart_restores_the_state_from_the_stream(tmp_path) -> None:
    stream = tmp_path / "events.jsonl"
    events = [_event(channel) for channel in sorted(SUPPORTED_CHANNELS)]
    events.append({**_event("mqtt", 2), "corrects": "evt-mqtt-1"})
    records = [build_enterprise_record(event, actor="adapter:test", at_us=1) for event in events]
    # A crash between the write and the acknowledgement makes the producer send the event again.
    write_jsonl(stream, [*records, records[0]])

    guard = EventReplayGuard()
    assert guard.restore(read_records([stream])) == len(events)
    assert all(guard.accept(event)[1] for event in events)
    with pytest.raises(EnterpriseEventConflict):
        guard.accept({**events[0], "metadata": {"ok": False}})
    assert guard.accept(_event("http", 9))[1] is False


def test_restore_refuses_a_damaged_stream_and_ignores_other_records() -> None:
    record = build_enterprise_record(_event("mqtt"), actor="adapter:test", at_us=1)
    assert EventReplayGuard().restore([{"event_id": "x"}, {"metadata": {"plan_event": {}}}]) == 0
    changed = {**record, "metadata": {**record["metadata"], "enterprise_event": {
        **record["metadata"]["enterprise_event"], "metadata": {"ok": False}}}}
    for damaged in (changed, {**record, "event_id": "other"}, {**record, "metadata": {"enterprise_event": "text"}}):
        with pytest.raises(ValueError):
            EventReplayGuard().restore([damaged])
