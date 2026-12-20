"""BUS-011 async bridge parity, non-blocking and lifecycle tests."""
from __future__ import annotations

import asyncio
import threading
import time

import pytest

from uribus.async_bridge import AsyncBridgeError, AsyncUriBusBridge


class FakeBus:
    def __init__(self, *, delay: float = 0.0) -> None:
        self.delay = delay
        self.calls = []
        self.closed = False
        self.finished = 0
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def call(self, uri, arguments=None, **kwargs):
        with self._lock:
            self.calls.append((uri, arguments, kwargs))
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self.delay:
                time.sleep(self.delay)
            return {"uri": uri, "arguments": arguments, "kwargs": kwargs}
        finally:
            with self._lock:
                self.active -= 1
                self.finished += 1

    def close(self):
        self.closed = True


def test_async_call_uses_same_semantic_core_and_shutdown_rejects_new_calls():
    async def scenario():
        bus = FakeBus()
        async with AsyncUriBusBridge(bus, max_concurrency=3) as bridge:
            result = await bridge.call("proc://svc/job/run", {"n": 1}, actor="user:test", roles=("reader",))
            assert result == {
                "uri": "proc://svc/job/run",
                "arguments": {"n": 1},
                "kwargs": {"actor": "user:test", "roles": ("reader",)},
            }
            assert bus.calls == [("proc://svc/job/run", {"n": 1}, {"actor": "user:test", "roles": ("reader",)})]
            assert bridge.stats()["max_concurrency"] == 3
        assert bridge.closed is True
        assert bus.closed is True
        with pytest.raises(AsyncBridgeError):
            await bridge.call("proc://svc/job/run")

    asyncio.run(scenario())


def test_event_loop_is_not_blocked_and_concurrency_is_bounded():
    async def scenario():
        bus = FakeBus(delay=0.03)
        bridge = AsyncUriBusBridge(bus, max_concurrency=2)
        ticks = 0
        stop = False

        async def ticker():
            nonlocal ticks
            while not stop:
                ticks += 1
                await asyncio.sleep(0.005)

        tick_task = asyncio.create_task(ticker())
        started = time.monotonic()
        results = await asyncio.gather(*[bridge.call("proc://svc/job/run", {"n": i}) for i in range(4)])
        elapsed = time.monotonic() - started
        stop = True
        await tick_task
        assert [item["arguments"]["n"] for item in results] == [0, 1, 2, 3]
        assert bus.max_active <= 2
        assert ticks >= 1
        assert elapsed >= 0.05
        assert bus.finished == 4
        summary = await bridge.shutdown()
        assert summary["active"] == 0 and summary["timed_out"] is False and summary["bus_closed"] is True

    asyncio.run(scenario())


def test_cancellation_propagates_and_shutdown_drains_thread():
    async def scenario():
        bus = FakeBus(delay=0.05)
        bridge = AsyncUriBusBridge(bus)
        task = asyncio.create_task(bridge.call("proc://svc/job/run", {"n": 1}))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert bridge.stats()["cancelled"] == 1
        summary = await bridge.shutdown(timeout_s=1.0)
        assert summary["timed_out"] is False
        assert summary["active"] == 0
        assert summary["cancelled"] == 1
        assert bus.closed is True
        assert bus.finished == 1

    asyncio.run(scenario())


def test_validation_and_shutdown_timeout():
    with pytest.raises(AsyncBridgeError):
        AsyncUriBusBridge(object())
    with pytest.raises(AsyncBridgeError):
        AsyncUriBusBridge(FakeBus(), max_concurrency=0)

    async def scenario():
        bus = FakeBus(delay=0.08)
        bridge = AsyncUriBusBridge(bus)
        task = asyncio.create_task(bridge.call("proc://svc/job/run", {"n": 1}))
        await asyncio.sleep(0.01)
        summary = await bridge.shutdown(timeout_s=0.01, close_bus=False)
        assert summary["timed_out"] is True
        assert summary["active"] == 1
        assert bus.closed is False
        await task
        final = await bridge.shutdown(close_bus=True)
        assert final["timed_out"] is False and final["active"] == 0 and bus.closed is True
        with pytest.raises(AsyncBridgeError):
            await bridge.shutdown(timeout_s=-1)

    asyncio.run(scenario())
