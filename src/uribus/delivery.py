"""Deterministic retry policy and durable dead-letter queue for URIBus (BUS-008).

The retry policy uses SHA-256-derived deterministic jitter so tests and replay
produce identical delays.  The dead-letter queue is a small SQLite-backed
store with controlled redrive limits and no external dependency.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Callable


def _canonical_payload(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _finite_nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) < 0:
        raise ValueError(f"{label} must be a finite non-negative number")
    return float(value)


@dataclass(frozen=True)
class RetryPolicy:
    """Bounded exponential backoff with deterministic jitter and elapsed budget."""

    max_attempts: int = 5
    base_delay_s: float = 0.5
    max_delay_s: float = 60.0
    jitter_ratio: float = 0.2
    max_elapsed_s: float = 30.0

    def __post_init__(self) -> None:
        for label, value in (
            ("base_delay_s", self.base_delay_s),
            ("max_delay_s", self.max_delay_s),
            ("max_elapsed_s", self.max_elapsed_s),
        ):
            _finite_nonnegative(value, label)
        if isinstance(self.max_attempts, bool) or not isinstance(self.max_attempts, int) or not 1 <= self.max_attempts <= 1000:
            raise ValueError("max_attempts must be an integer from 1 to 1000")
        if isinstance(self.jitter_ratio, bool) or not isinstance(self.jitter_ratio, (int, float)) or not 0.0 <= float(self.jitter_ratio) <= 1.0:
            raise ValueError("jitter_ratio must be between 0 and 1")

    def delay_for_attempt(self, attempt: int, *, key: str = "") -> float:
        """Return deterministic delay before retry number ``attempt`` (1-based)."""
        if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
            raise ValueError("attempt must be a positive integer")
        exponent = min(attempt - 1, 1024)
        raw = self.base_delay_s * float(2 ** exponent)
        raw = min(raw, float(self.max_delay_s))
        if self.jitter_ratio == 0.0 or raw == 0.0:
            return raw
        digest = hashlib.sha256(f"{key}\x00{attempt}".encode("utf-8")).digest()
        unit = int.from_bytes(digest[:8], "big") / float(2**64 - 1)
        factor = 1.0 + float(self.jitter_ratio) * (2.0 * unit - 1.0)
        return max(0.0, min(float(self.max_delay_s), raw * factor))

    def should_retry(self, completed_attempts: int, *, elapsed_s: float = 0.0) -> bool:
        if isinstance(completed_attempts, bool) or not isinstance(completed_attempts, int) or completed_attempts < 0:
            raise ValueError("completed_attempts must be a non-negative integer")
        elapsed = _finite_nonnegative(elapsed_s, "elapsed_s")
        return completed_attempts < self.max_attempts and elapsed < self.max_elapsed_s

    def next_delay(self, completed_attempts: int, *, elapsed_s: float = 0.0, key: str = "") -> float | None:
        if not self.should_retry(completed_attempts, elapsed_s=elapsed_s):
            return None
        return self.delay_for_attempt(max(1, completed_attempts), key=key)


@dataclass(frozen=True)
class RetryDecision:
    retry: bool
    delay_s: float | None
    reason: str


class RetryBudget:
    """Deterministic in-memory retry budget shared across a bounded workflow."""

    def __init__(self, max_retries: int = 100) -> None:
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        self._max_retries = max_retries
        self._remaining = max_retries
        self._lock = threading.Lock()

    @property
    def remaining(self) -> int:
        with self._lock:
            return self._remaining

    def consume(self, count: int = 1) -> bool:
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError("count must be a non-negative integer")
        with self._lock:
            if count > self._remaining:
                return False
            self._remaining -= count
            return True

    def reset(self) -> None:
        with self._lock:
            self._remaining = self._max_retries


def evaluate_retry(
    policy: RetryPolicy,
    completed_attempts: int,
    *,
    elapsed_s: float = 0.0,
    key: str = "",
    budget: RetryBudget | None = None,
) -> RetryDecision:
    """Return a deterministic retry decision without sleeping or consuming time."""
    if completed_attempts >= policy.max_attempts:
        return RetryDecision(False, None, "max_attempts")
    if _finite_nonnegative(elapsed_s, "elapsed_s") >= policy.max_elapsed_s:
        return RetryDecision(False, None, "timeout_budget")
    if budget is not None and budget.remaining <= 0:
        return RetryDecision(False, None, "retry_budget")
    if budget is not None and not budget.consume(1):
        return RetryDecision(False, None, "retry_budget")
    return RetryDecision(True, policy.delay_for_attempt(max(1, completed_attempts), key=key), "retry")


class DeadLetterQueue:
    """Durable SQLite dead-letter store with bounded, controlled redrive."""

    def __init__(self, path: str | Path, *, max_redrive_attempts: int = 5) -> None:
        if isinstance(max_redrive_attempts, bool) or not isinstance(max_redrive_attempts, int) or max_redrive_attempts < 0:
            raise ValueError("max_redrive_attempts must be a non-negative integer")
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_redrive_attempts = max_redrive_attempts
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, timeout=10.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS dlq_messages (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    id TEXT NOT NULL UNIQUE,
                    subject TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    redrive_attempts INTEGER NOT NULL DEFAULT 0,
                    reason TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'dead',
                    created_at_s REAL,
                    updated_at_s REAL
                );
                CREATE INDEX IF NOT EXISTS idx_dlq_subject ON dlq_messages(subject, seq);
                """
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "DeadLetterQueue":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    @staticmethod
    def _message_id(subject: str, payload_json: str, message_id: str | None) -> str:
        if message_id is not None:
            if not isinstance(message_id, str) or not message_id.strip():
                raise ValueError("message_id must be a non-empty string")
            return message_id.strip()
        return "dlq-" + hashlib.sha256(f"{subject}\x00{payload_json}".encode("utf-8")).hexdigest()[:24]

    def dead_letter(
        self,
        subject: str,
        payload: Any,
        *,
        error: str = "",
        attempts: int = 0,
        message_id: str | None = None,
        at_s: float | None = None,
    ) -> str:
        if not isinstance(subject, str) or not subject.strip():
            raise ValueError("subject must be a non-empty string")
        if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 0:
            raise ValueError("attempts must be a non-negative integer")
        payload_json = _canonical_payload(payload)
        identifier = self._message_id(subject.strip(), payload_json, message_id)
        reason = str(error or "")[:2048]
        when = None if at_s is None else _finite_nonnegative(at_s, "at_s")
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT seq FROM dlq_messages WHERE id = ?", (identifier,)
            ).fetchone()
            if existing is None:
                self._conn.execute(
                    "INSERT INTO dlq_messages (id, subject, payload_json, attempts, reason, status, created_at_s, updated_at_s) "
                    "VALUES (?, ?, ?, ?, ?, 'dead', ?, ?)",
                    (identifier, subject.strip(), payload_json, attempts, reason, when, when),
                )
            else:
                self._conn.execute(
                    "UPDATE dlq_messages SET attempts = ?, reason = ?, status = 'dead', updated_at_s = ? WHERE id = ?",
                    (attempts, reason, when, identifier),
                )
        return identifier

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "seq": int(row["seq"]),
            "id": row["id"],
            "subject": row["subject"],
            "payload": json.loads(row["payload_json"]),
            "attempts": int(row["attempts"]),
            "redrive_attempts": int(row["redrive_attempts"]),
            "reason": row["reason"],
            "status": row["status"],
            "created_at_s": row["created_at_s"],
            "updated_at_s": row["updated_at_s"],
        }

    def get(self, message_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM dlq_messages WHERE id = ?", (message_id,)).fetchone()
        return None if row is None else self._row(row)

    def list_dead(self, *, limit: int = 100, subject_prefix: str | None = None) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000")
        with self._lock:
            if subject_prefix:
                escaped = subject_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                rows = self._conn.execute(
                    "SELECT * FROM dlq_messages WHERE subject LIKE ? ESCAPE '\\' AND status != 'redriven' ORDER BY seq LIMIT ?",
                    (escaped + "%", limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM dlq_messages WHERE status != 'redriven' ORDER BY seq LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row(row) for row in rows]

    def redrive(
        self,
        message_id: str,
        handler: Callable[[str, Any], Any],
        *,
        now_s: float | None = None,
    ) -> dict[str, Any]:
        """Attempt one controlled redrive; failures stay durable and update state."""
        if not callable(handler):
            raise ValueError("handler must be callable")
        when = None if now_s is None else _finite_nonnegative(now_s, "now_s")
        with self._lock:
            row = self._conn.execute("SELECT * FROM dlq_messages WHERE id = ?", (message_id,)).fetchone()
            if row is None:
                return {"status": "missing", "message_id": message_id}
            if row["status"] == "redriven":
                return {"status": "already_redriven", "message_id": message_id}
            if row["status"] == "exhausted" or int(row["redrive_attempts"]) >= self.max_redrive_attempts:
                with self._conn:
                    self._conn.execute(
                        "UPDATE dlq_messages SET status = 'exhausted' WHERE id = ?", (message_id,)
                    )
                return {"status": "exhausted", "message_id": message_id}
            attempt_number = int(row["redrive_attempts"]) + 1
            with self._conn:
                self._conn.execute(
                    "UPDATE dlq_messages SET redrive_attempts = ? WHERE id = ?",
                    (attempt_number, message_id),
                )
            subject, payload = row["subject"], json.loads(row["payload_json"])
        try:
            handler(subject, payload)
        except Exception as exc:  # noqa: BLE001 - failure is recorded, not hidden
            status = "exhausted" if attempt_number >= self.max_redrive_attempts else "dead"
            with self._lock, self._conn:
                self._conn.execute(
                    "UPDATE dlq_messages SET status = ?, reason = ?, updated_at_s = ? WHERE id = ?",
                    (status, str(exc)[:2048], when, message_id),
                )
            return {
                "status": status,
                "message_id": message_id,
                "redrive_attempts": attempt_number,
                "error": str(exc)[:512],
            }
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE dlq_messages SET status = 'redriven', updated_at_s = ? WHERE id = ?",
                (when, message_id),
            )
        return {"status": "redriven", "message_id": message_id, "redrive_attempts": attempt_number}

    def redrive_all(
        self,
        handler: Callable[[str, Any], Any],
        *,
        limit: int = 100,
        subject_prefix: str | None = None,
        now_s: float | None = None,
    ) -> dict[str, Any]:
        messages = self.list_dead(limit=limit, subject_prefix=subject_prefix)
        results = [self.redrive(message["id"], handler, now_s=now_s) for message in messages]
        counts: dict[str, int] = {}
        for result in results:
            status = str(result["status"])
            counts[status] = counts.get(status, 0) + 1
        return {"schema": "uritime.uribus.dlq-redrive/v1", "attempted": len(messages), "counts": counts, "results": results}


__all__ = [
    "DeadLetterQueue",
    "RetryBudget",
    "RetryDecision",
    "RetryPolicy",
    "evaluate_retry",
]
