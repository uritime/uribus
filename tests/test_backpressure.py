"""BUS-009 bounded queue backpressure regression tests."""
from __future__ import annotations

import pytest

from uribus.backpressure import (
    BoundedQueue,
    QueueClosedError,
    QueueEmptyError,
    QueueFullError,
)


def test_bounded_queue_fifo_and_raise_policy_counts():
    queue = BoundedQueue(2, overflow="raise")
    assert queue.put("a") == "enqueued"
    assert queue.put("b") == "enqueued"
    with pytest.raises(QueueFullError):
        queue.put("c", timeout_s=0)
    stats = queue.stats()
    assert stats["size"] == 2
    assert stats["enqueued"] == 2
    assert stats["rejected"] == 1
    assert stats["max_size_observed"] == 2
    assert queue.peek() == "a"
    assert queue.get() == "a"
    assert queue.get() == "b"
    with pytest.raises(QueueEmptyError):
        queue.get(timeout_s=0)
    assert queue.stats()["dequeued"] == 2


def test_drop_oldest_and_drop_newest_are_deterministic():
    oldest = BoundedQueue(2, overflow="drop_oldest")
    assert oldest.put(1) == "enqueued"
    assert oldest.put(2) == "enqueued"
    assert oldest.put(3) == "dropped_oldest"
    assert oldest.drain() == [2, 3]
    assert oldest.stats()["dropped_oldest"] == 1
    assert oldest.stats()["max_size_observed"] == 2

    newest = BoundedQueue(2, overflow="drop_newest")
    assert newest.put(1) == "enqueued"
    assert newest.put(2) == "enqueued"
    assert newest.put(3) == "dropped_newest"
    assert newest.peek() == 1
    assert newest.drain(max_items=1) == [1]
    assert newest.get() == 2
    stats = newest.stats()
    assert stats["dropped_newest"] == 1
    assert stats["dequeued"] == 2


def test_block_timeout_close_and_validation():
    queue = BoundedQueue(1, overflow="block")
    assert queue.put("x") == "enqueued"
    with pytest.raises(QueueFullError):
        queue.put("y", timeout_s=0)
    queue.close()
    with pytest.raises(QueueClosedError):
        queue.put("z")
    with pytest.raises(QueueClosedError):
        queue.peek()
    assert queue.drain() == ["x"]
    with pytest.raises(QueueClosedError):
        queue.get()
    with pytest.raises(ValueError):
        BoundedQueue(0)
    with pytest.raises(ValueError):
        BoundedQueue(1, overflow="unknown")
    with pytest.raises(ValueError):
        queue.put(1, timeout_s=-1)
    with pytest.raises(ValueError):
        queue.drain(max_items=-1)
