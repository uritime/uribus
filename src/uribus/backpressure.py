"""Bounded deterministic backpressure queue for URIBus (BUS-009).

A ``BoundedQueue`` has an explicit capacity and overflow policy.  Counters are
deterministic and expose every accepted, dropped and rejected item so callers
can apply backpressure without unbounded memory growth.
"""
from __future__ import annotations

from collections import deque
import math
import threading
import time
from typing import Any

SCHEMA = "uritime.uribus.backpressure/v1"
VALID_OVERFLOWS = frozenset({"raise", "block", "drop_oldest", "drop_newest"})


class BackpressureError(RuntimeError):
    """Base failure for bounded queue operations."""


class QueueFullError(BackpressureError):
    """The queue is at capacity and the overflow policy refuses the item."""


class QueueEmptyError(BackpressureError):
    """No item is available within the requested wait timeout."""


class QueueClosedError(BackpressureError):
    """The queue was closed."""


def _validate_timeout(timeout_s: float | None) -> float | None:
    if timeout_s is None:
        return None
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or not math.isfinite(float(timeout_s)) or float(timeout_s) < 0:
        raise ValueError("timeout_s must be a finite non-negative number or None")
    return float(timeout_s)


class BoundedQueue:
    """Thread-safe bounded FIFO with deterministic overflow accounting."""

    def __init__(self, capacity: int, *, overflow: str = "raise") -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        if overflow not in VALID_OVERFLOWS:
            raise ValueError(f"overflow must be one of {sorted(VALID_OVERFLOWS)}")
        self.capacity = capacity
        self.overflow = overflow
        self._items: deque[Any] = deque()
        self._condition = threading.Condition()
        self._closed = False
        self._enqueued = 0
        self._dequeued = 0
        self._dropped_oldest = 0
        self._dropped_newest = 0
        self._rejected = 0
        self._max_size_observed = 0

    @property
    def closed(self) -> bool:
        with self._condition:
            return self._closed

    def __len__(self) -> int:
        with self._condition:
            return len(self._items)

    def put(self, item: Any, *, timeout_s: float | None = None) -> str:
        """Enqueue one item and return the deterministic outcome string."""
        timeout = _validate_timeout(timeout_s)
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._condition:
            if self._closed:
                raise QueueClosedError("queue is closed")
            if len(self._items) < self.capacity:
                return self._append(item)
            if self.overflow == "drop_oldest":
                self._items.popleft()
                self._dropped_oldest += 1
                return self._append(item, "dropped_oldest")
            if self.overflow == "drop_newest":
                self._dropped_newest += 1
                return "dropped_newest"
            if self.overflow == "raise":
                self._rejected += 1
                raise QueueFullError(f"queue capacity {self.capacity} exceeded")
            while len(self._items) >= self.capacity and not self._closed:
                if deadline is None:
                    self._condition.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._rejected += 1
                    raise QueueFullError(f"queue capacity {self.capacity} exceeded after timeout")
                self._condition.wait(remaining)
            if self._closed:
                raise QueueClosedError("queue is closed")
            return self._append(item)

    def _append(self, item: Any, outcome: str = "enqueued") -> str:
        self._items.append(item)
        self._enqueued += 1
        if len(self._items) > self._max_size_observed:
            self._max_size_observed = len(self._items)
        self._condition.notify()
        return outcome

    def get(self, *, timeout_s: float | None = None) -> Any:
        """Dequeue the oldest item or raise on empty/timeout/closed."""
        timeout = _validate_timeout(timeout_s)
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._condition:
            while not self._items:
                if self._closed:
                    raise QueueClosedError("queue is closed")
                if deadline is None:
                    self._condition.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise QueueEmptyError("queue is empty after timeout")
                self._condition.wait(remaining)
            item = self._items.popleft()
            self._dequeued += 1
            self._condition.notify_all()
            return item

    def peek(self) -> Any:
        with self._condition:
            if self._closed:
                raise QueueClosedError("queue is closed")
            if not self._items:
                raise QueueEmptyError("queue is empty")
            return self._items[0]

    def drain(self, *, max_items: int | None = None) -> list[Any]:
        if max_items is not None and (isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < 0):
            raise ValueError("max_items must be a non-negative integer or None")
        with self._condition:
            count = len(self._items) if max_items is None else min(max_items, len(self._items))
            items = [self._items.popleft() for _ in range(count)]
            self._dequeued += count
            if count:
                self._condition.notify_all()
            return items

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()

    def stats(self) -> dict[str, Any]:
        with self._condition:
            return {
                "schema": SCHEMA,
                "capacity": self.capacity,
                "size": len(self._items),
                "overflow": self.overflow,
                "enqueued": self._enqueued,
                "dequeued": self._dequeued,
                "dropped_oldest": self._dropped_oldest,
                "dropped_newest": self._dropped_newest,
                "rejected": self._rejected,
                "max_size_observed": self._max_size_observed,
                "closed": self._closed,
            }


__all__ = [
    "BackpressureError",
    "BoundedQueue",
    "QueueClosedError",
    "QueueEmptyError",
    "QueueFullError",
    "SCHEMA",
    "VALID_OVERFLOWS",
]
