"""Durable per-consumer subscription cursors for URIBus (BUS-010).

Cursors are persisted in SQLite keyed by ``(consumer_id, stream)``.  Delivery
advances the delivery frontier, ``ack`` commits progress, ``resume`` replays
unacked records and ``replay`` is a read-only historical view.  Consumers are
isolated from one another.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import math
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterable, Mapping

SCHEMA = "uritime.uribus.subscriptions/v1"


class SubscriptionError(ValueError):
    """Invalid cursor state or request."""


@dataclass(frozen=True)
class SubscriptionCursor:
    consumer_id: str
    stream: str
    next_position: int
    acked_position: int
    updated_at_s: float | None = None
    schema: str = SCHEMA

    @property
    def delivered_position(self) -> int:
        return self.next_position - 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "consumer_id": self.consumer_id,
            "stream": self.stream,
            "next_position": self.next_position,
            "acked_position": self.acked_position,
            "delivered_position": self.delivered_position,
            "updated_at_s": self.updated_at_s,
        }


def _text(value: Any, label: str, *, maximum: int = 256) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(ch) < 32 for ch in value):
        raise SubscriptionError(f"{label} must be a bounded non-empty string")
    return value.strip()


def _nonnegative_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise SubscriptionError(f"{label} must be a non-negative integer")
    return value


def _timestamp(value: Any, label: str = "at_s") -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) < 0:
        raise SubscriptionError(f"{label} must be a finite non-negative number or None")
    return float(value)


def _record_seq(record: Mapping[str, Any], fallback: int) -> int:
    value = record.get("seq")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return fallback


def _ordered(records: Iterable[Mapping[str, Any]]) -> list[tuple[int, int, Mapping[str, Any]]]:
    items: list[tuple[int, int, Mapping[str, Any]]] = []
    all_sequenced = True
    for index, record in enumerate(records):
        if not isinstance(record, Mapping):
            raise SubscriptionError("records must be mappings")
        if isinstance(record.get("seq"), bool) or not isinstance(record.get("seq"), int):
            all_sequenced = False
        items.append((_record_seq(record, index), index, record))
    if all_sequenced:
        items.sort(key=lambda item: (item[0], item[1]))
    return items


class DurableSubscriptionStore:
    """SQLite-backed durable cursors with ack/resume/replay and isolation."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, timeout=10.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS subscription_cursors (
                    consumer_id TEXT NOT NULL,
                    stream TEXT NOT NULL,
                    next_position INTEGER NOT NULL DEFAULT 0,
                    acked_position INTEGER NOT NULL DEFAULT -1,
                    updated_at_s REAL,
                    PRIMARY KEY (consumer_id, stream)
                );
                CREATE INDEX IF NOT EXISTS idx_subscription_stream ON subscription_cursors(stream, consumer_id);
                CREATE TABLE IF NOT EXISTS subscription_state (
                    consumer_id TEXT NOT NULL,
                    stream TEXT NOT NULL,
                    acked_position INTEGER NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at_s REAL,
                    PRIMARY KEY (consumer_id, stream)
                );
                """
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "DurableSubscriptionStore":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    @staticmethod
    def _cursor(row: sqlite3.Row) -> SubscriptionCursor:
        return SubscriptionCursor(
            consumer_id=row["consumer_id"],
            stream=row["stream"],
            next_position=int(row["next_position"]),
            acked_position=int(row["acked_position"]),
            updated_at_s=row["updated_at_s"],
        )

    def _fetch_cursor(self, consumer_id: str, stream: str) -> sqlite3.Row | None:
        return self._conn.execute(
            "SELECT * FROM subscription_cursors WHERE consumer_id = ? AND stream = ?",
            (consumer_id, stream),
        ).fetchone()

    def register(
        self,
        consumer_id: str,
        stream: str,
        *,
        start_position: int = 0,
        at_s: float | None = None,
    ) -> SubscriptionCursor:
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        start = _nonnegative_int(start_position, "start_position")
        when = _timestamp(at_s)
        with self._lock, self._conn:
            existing = self._fetch_cursor(consumer, topic)
            if existing is not None:
                return self._cursor(existing)
            self._conn.execute(
                "INSERT INTO subscription_cursors (consumer_id, stream, next_position, acked_position, updated_at_s) "
                "VALUES (?, ?, ?, ?, ?)",
                (consumer, topic, start, start - 1, when),
            )
            row = self._fetch_cursor(consumer, topic)
            assert row is not None
            return self._cursor(row)

    def cursor(self, consumer_id: str, stream: str) -> SubscriptionCursor | None:
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        with self._lock:
            row = self._fetch_cursor(consumer, topic)
        return None if row is None else self._cursor(row)

    def list_cursors(self, *, stream: str | None = None) -> list[SubscriptionCursor]:
        with self._lock:
            if stream is None:
                rows = self._conn.execute(
                    "SELECT * FROM subscription_cursors ORDER BY stream, consumer_id"
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM subscription_cursors WHERE stream = ? ORDER BY consumer_id",
                    (_text(stream, "stream"),),
                ).fetchall()
        return [self._cursor(row) for row in rows]

    def _require(self, consumer: str, topic: str) -> SubscriptionCursor:
        cursor = self.cursor(consumer, topic)
        if cursor is None:
            raise SubscriptionError("subscription cursor is not registered")
        return cursor

    def fetch(
        self,
        consumer_id: str,
        stream: str,
        records: Iterable[Mapping[str, Any]],
        *,
        limit: int = 100,
        at_s: float | None = None,
    ) -> list[dict[str, Any]]:
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise SubscriptionError("limit must be an integer from 1 to 1000")
        when = _timestamp(at_s)
        ordered = _ordered(records)
        with self._lock, self._conn:
            row = self._fetch_cursor(consumer, topic)
            if row is None:
                raise SubscriptionError("subscription cursor is not registered")
            next_position = int(row["next_position"])
            selected = [(seq, record) for seq, _index, record in ordered if seq >= next_position]
            if not selected:
                return []
            selected = selected[:limit]
            new_next = selected[-1][0] + 1
            self._conn.execute(
                "UPDATE subscription_cursors SET next_position = ?, updated_at_s = ? WHERE consumer_id = ? AND stream = ?",
                (new_next, when, consumer, topic),
            )
        return [copy.deepcopy(dict(record)) for _seq, record in selected]

    def ack(
        self,
        consumer_id: str,
        stream: str,
        position: int,
        *,
        at_s: float | None = None,
    ) -> SubscriptionCursor:
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        position = _nonnegative_int(position, "position")
        when = _timestamp(at_s)
        with self._lock, self._conn:
            row = self._fetch_cursor(consumer, topic)
            if row is None:
                raise SubscriptionError("subscription cursor is not registered")
            cursor = self._cursor(row)
            if position > cursor.delivered_position:
                raise SubscriptionError("cannot ack a position that has not been delivered")
            if position <= cursor.acked_position:
                return cursor
            self._conn.execute(
                "UPDATE subscription_cursors SET acked_position = ?, next_position = ?, updated_at_s = ? "
                "WHERE consumer_id = ? AND stream = ?",
                (position, max(cursor.next_position, position + 1), when, consumer, topic),
            )
            updated = self._fetch_cursor(consumer, topic)
            assert updated is not None
            return self._cursor(updated)

    def ack_with_state(
        self,
        consumer_id: str,
        stream: str,
        position: int,
        state_json: str,
        *,
        at_s: float | None = None,
    ) -> SubscriptionCursor:
        """Advance ``acked_position`` and persist serialized consumer state in one transaction."""
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        position = _nonnegative_int(position, "position")
        if not isinstance(state_json, str) or not state_json:
            raise SubscriptionError("state_json must be a non-empty string")
        when = _timestamp(at_s)
        with self._lock, self._conn:
            row = self._fetch_cursor(consumer, topic)
            if row is None:
                raise SubscriptionError("subscription cursor is not registered")
            cursor = self._cursor(row)
            if position > cursor.delivered_position:
                raise SubscriptionError("cannot ack a position that has not been delivered")
            if position < cursor.acked_position:
                raise SubscriptionError("cannot commit state behind acked_position")
            self._conn.execute(
                "UPDATE subscription_cursors SET acked_position = ?, next_position = ?, updated_at_s = ? "
                "WHERE consumer_id = ? AND stream = ?",
                (position, max(cursor.next_position, position + 1), when, consumer, topic),
            )
            self._conn.execute(
                "INSERT INTO subscription_state (consumer_id, stream, acked_position, state_json, updated_at_s) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(consumer_id, stream) DO UPDATE SET "
                "acked_position = excluded.acked_position, state_json = excluded.state_json, "
                "updated_at_s = excluded.updated_at_s",
                (consumer, topic, position, state_json, when),
            )
            updated = self._fetch_cursor(consumer, topic)
            assert updated is not None
            return self._cursor(updated)

    def load_state(self, consumer_id: str, stream: str) -> tuple[int, str] | None:
        """Return ``(acked_position, state_json)`` saved with the cursor, or None."""
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        with self._lock:
            row = self._conn.execute(
                "SELECT acked_position, state_json FROM subscription_state WHERE consumer_id = ? AND stream = ?",
                (consumer, topic),
            ).fetchone()
        if row is None:
            return None
        return int(row["acked_position"]), str(row["state_json"])

    def resume(self, consumer_id: str, stream: str, *, at_s: float | None = None) -> SubscriptionCursor:
        """Reset the delivery frontier to the first unacked position."""
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        when = _timestamp(at_s)
        with self._lock, self._conn:
            row = self._fetch_cursor(consumer, topic)
            if row is None:
                raise SubscriptionError("subscription cursor is not registered")
            cursor = self._cursor(row)
            next_position = cursor.acked_position + 1
            self._conn.execute(
                "UPDATE subscription_cursors SET next_position = ?, updated_at_s = ? WHERE consumer_id = ? AND stream = ?",
                (next_position, when, consumer, topic),
            )
            updated = self._fetch_cursor(consumer, topic)
            assert updated is not None
            return self._cursor(updated)

    def replay(
        self,
        consumer_id: str,
        stream: str,
        records: Iterable[Mapping[str, Any]],
        *,
        from_position: int | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Read-only replay from an explicit position or the first unacked record."""
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise SubscriptionError("limit must be an integer from 1 to 1000")
        if from_position is not None:
            from_position = _nonnegative_int(from_position, "from_position")
        ordered = _ordered(records)
        cursor = self._require(consumer, topic)
        start = cursor.acked_position + 1 if from_position is None else from_position
        selected = [record for seq, _index, record in ordered if seq >= start][:limit]
        return [copy.deepcopy(dict(record)) for record in selected]

    def rewind(
        self,
        consumer_id: str,
        stream: str,
        position: int,
        *,
        at_s: float | None = None,
    ) -> SubscriptionCursor:
        consumer = _text(consumer_id, "consumer_id")
        topic = _text(stream, "stream")
        position = _nonnegative_int(position, "position")
        when = _timestamp(at_s)
        with self._lock, self._conn:
            row = self._fetch_cursor(consumer, topic)
            if row is None:
                raise SubscriptionError("subscription cursor is not registered")
            self._conn.execute(
                "UPDATE subscription_cursors SET next_position = ?, acked_position = ?, updated_at_s = ? "
                "WHERE consumer_id = ? AND stream = ?",
                (position, position - 1, when, consumer, topic),
            )
            self._conn.execute(
                "DELETE FROM subscription_state WHERE consumer_id = ? AND stream = ?",
                (consumer, topic),
            )
            updated = self._fetch_cursor(consumer, topic)
            assert updated is not None
            return self._cursor(updated)


__all__ = [
    "DurableSubscriptionStore",
    "SCHEMA",
    "SubscriptionCursor",
    "SubscriptionError",
]
