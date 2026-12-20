"""BUS-010 durable subscription cursor ack/resume/replay/isolation tests."""
from __future__ import annotations

from pathlib import Path

import pytest

from uribus.subscriptions import DurableSubscriptionStore, SubscriptionError


def _records():
    return [
        {"event_id": f"e{i}", "seq": i, "kind": "log"} for i in range(1, 4)
    ]


def test_fetch_ack_resume_and_read_only_replay(tmp_path: Path):
    path = tmp_path / "subs.sqlite3"
    with DurableSubscriptionStore(path) as store:
        cursor = store.register("consumer-a", "stream-1", at_s=10.0)
        assert cursor.next_position == 0 and cursor.acked_position == -1

        first = store.fetch("consumer-a", "stream-1", _records(), limit=2, at_s=11.0)
        assert [r["event_id"] for r in first] == ["e1", "e2"]
        current = store.cursor("consumer-a", "stream-1")
        assert current.next_position == 3 and current.delivered_position == 2
        assert current.updated_at_s == 11.0

        acked = store.ack("consumer-a", "stream-1", 1, at_s=12.0)
        assert acked.acked_position == 1 and acked.next_position == 3

        replay = store.replay("consumer-a", "stream-1", _records())
        assert [r["event_id"] for r in replay] == ["e2", "e3"]
        assert store.replay("consumer-a", "stream-1", _records(), from_position=1) == _records()
        assert store.cursor("consumer-a", "stream-1").next_position == 3

        resumed = store.resume("consumer-a", "stream-1", at_s=13.0)
        assert resumed.next_position == 2 and resumed.acked_position == 1
        redelivered = store.fetch("consumer-a", "stream-1", _records(), limit=10)
        assert [r["event_id"] for r in redelivered] == ["e2", "e3"]

        rewound = store.rewind("consumer-a", "stream-1", 1, at_s=14.0)
        assert rewound.next_position == 1 and rewound.acked_position == 0
        assert [r["event_id"] for r in store.fetch("consumer-a", "stream-1", _records())] == ["e1", "e2", "e3"]


def test_consumer_and_stream_isolation_and_persistence(tmp_path: Path):
    path = tmp_path / "subs.sqlite3"
    with DurableSubscriptionStore(path) as store:
        store.register("a", "stream-1", at_s=1.0)
        store.register("b", "stream-1", at_s=1.0)
        store.register("a", "stream-2", at_s=1.0)
        assert [c.to_dict()["consumer_id"] for c in store.list_cursors(stream="stream-1")] == ["a", "b"]
        assert len(store.list_cursors()) == 3

        assert len(store.fetch("a", "stream-1", _records(), limit=2)) == 2
        assert store.cursor("b", "stream-1").next_position == 0
        assert store.cursor("a", "stream-2").next_position == 0
        assert [r["event_id"] for r in store.fetch("b", "stream-1", _records())] == ["e1", "e2", "e3"]
        assert store.ack("a", "stream-1", 1).acked_position == 1

    with DurableSubscriptionStore(path) as reopened:
        restored = reopened.cursor("a", "stream-1")
        assert restored.next_position == 3
        assert restored.acked_position == 1
        resumed = reopened.resume("a", "stream-1")
        assert resumed.next_position == 2
        assert [r["event_id"] for r in reopened.fetch("a", "stream-1", _records())] == ["e2", "e3"]


def test_cursor_errors_and_validation(tmp_path: Path):
    with DurableSubscriptionStore(tmp_path / "s.sqlite3") as store:
        with pytest.raises(SubscriptionError):
            store.fetch("missing", "stream-1", _records())
        store.register("a", "stream-1")
        with pytest.raises(SubscriptionError):
            store.ack("a", "stream-1", 0)
        with pytest.raises(SubscriptionError):
            store.ack("a", "stream-1", 1)
        store.fetch("a", "stream-1", _records(), limit=1)
        with pytest.raises(SubscriptionError):
            store.ack("a", "stream-1", 2)
        assert store.ack("a", "stream-1", 0).acked_position == 0
        assert store.ack("a", "stream-1", 0).acked_position == 0
        with pytest.raises(SubscriptionError):
            store.register("", "stream-1")
        with pytest.raises(SubscriptionError):
            store.fetch("a", "stream-1", _records(), limit=0)
        with pytest.raises(SubscriptionError):
            store.replay("a", "stream-1", _records(), from_position=-1)
        with pytest.raises(SubscriptionError):
            store.rewind("a", "stream-1", -1)
        with pytest.raises(SubscriptionError):
            store.register("a", "stream-1", at_s=float("nan"))
