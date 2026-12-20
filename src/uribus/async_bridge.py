"""Async bridge over the single URIBus semantic core (BUS-011).

All calls delegate to the existing synchronous ``UriBus.call``.  The bridge
never reimplements routing, authorization or idempotency; it only bounds
concurrency, keeps the event loop responsive and coordinates cancellation and
shutdown.
"""
from __future__ import annotations

import asyncio
import inspect
import math
from typing import Any

SCHEMA = "uritime.uribus.async-bridge/v1"


class AsyncBridgeError(RuntimeError):
    """Async bridge lifecycle or configuration error."""


def _timeout(value: Any, label: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) < 0:
        raise AsyncBridgeError(f"{label} must be a finite non-negative number or None")
    return float(value)


class AsyncUriBusBridge:
    """Cancellation-aware async facade delegating to ``bus.call``."""

    def __init__(self, bus: Any, *, max_concurrency: int = 8) -> None:
        if not callable(getattr(bus, "call", None)):
            raise AsyncBridgeError("bus must provide a callable call()")
        if isinstance(max_concurrency, bool) or not isinstance(max_concurrency, int) or max_concurrency < 1:
            raise AsyncBridgeError("max_concurrency must be a positive integer")
        self.bus = bus
        self.max_concurrency = max_concurrency
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._idle = asyncio.Event()
        self._idle.set()
        self._active = 0
        self._cancelled = 0
        self._closed = False

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def active(self) -> int:
        return self._active

    def stats(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "max_concurrency": self.max_concurrency,
            "active": self._active,
            "cancelled": self._cancelled,
            "closed": self._closed,
        }

    async def call(self, uri: Any, arguments: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]:
        if self._closed:
            raise AsyncBridgeError("async bridge is closed")
        await self._semaphore.acquire()
        if self._closed:
            self._semaphore.release()
            raise AsyncBridgeError("async bridge is closed")
        loop = asyncio.get_running_loop()
        self._active += 1
        self._idle.clear()

        def finished() -> None:
            self._active -= 1
            self._semaphore.release()
            if self._active == 0:
                self._idle.set()

        def runner() -> Any:
            try:
                return self.bus.call(uri, arguments, **kwargs)
            finally:
                try:
                    loop.call_soon_threadsafe(finished)
                except RuntimeError:
                    pass

        try:
            return await asyncio.to_thread(runner)
        except asyncio.CancelledError:
            self._cancelled += 1
            raise

    async def shutdown(self, *, timeout_s: float | None = None, close_bus: bool = True) -> dict[str, Any]:
        timeout = _timeout(timeout_s, "timeout_s")
        self._closed = True
        timed_out = False
        if self._active:
            if timeout == 0:
                timed_out = True
            else:
                try:
                    await asyncio.wait_for(self._idle.wait(), timeout)
                except asyncio.TimeoutError:
                    timed_out = True
        bus_closed = False
        if close_bus and not timed_out:
            close = getattr(self.bus, "close", None)
            if callable(close):
                result = close()
                if inspect.isawaitable(result):
                    await result
                bus_closed = True
        return {
            "schema": SCHEMA,
            "closed": True,
            "active": self._active,
            "timed_out": timed_out,
            "bus_closed": bus_closed,
            "cancelled": self._cancelled,
        }

    async def __aenter__(self) -> "AsyncUriBusBridge":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.shutdown()


__all__ = ["AsyncBridgeError", "AsyncUriBusBridge", "SCHEMA"]
