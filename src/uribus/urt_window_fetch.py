"""Bounded URT-window parallel context fetcher with scope isolation and gap reporting (UB-04)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait
import math
import time
from typing import Any, Callable

from .bus_benchmark import percentile

SCHEMA = "uritime.uribus.urt-window-fetch/v1"
NETWORK_MODES = ("synthetic_local", "network")


def fetch_urt_window_context(
    requests: list[dict[str, Any]],
    fetcher: Callable[[dict[str, Any]], dict[str, Any]],
    *,
    tenant: str,
    session: str,
    as_of_us: int,
    start_us: int,
    end_us: int,
    deadline_s: float = 1.0,
    max_concurrency: int = 4,
    network_mode: str = "synthetic_local",
) -> dict[str, Any]:
    """Fetch bounded context records for one tenant/session URT window without foreign scope access.

    The function returns at the deadline, also when a fetch is still running. Python cannot stop a running
    thread, so ``fetcher`` needs its own timeout; its late result is dropped. ``network_mode`` is what the
    caller says about ``fetcher`` and is not checked here.
    """
    if not tenant or not session:
        raise ValueError("tenant and session are required")
    if start_us > end_us or as_of_us < start_us:
        raise ValueError("invalid URT window bounds")
    if max_concurrency < 1 or not (math.isfinite(deadline_s) and deadline_s > 0):
        raise ValueError("max_concurrency must be >= 1 and deadline_s > 0")
    if network_mode not in NETWORK_MODES:
        raise ValueError(f"network_mode must be one of {NETWORK_MODES}")

    allowed: list[dict[str, Any]] = []
    gaps: list[dict[str, str]] = []
    for req in requests:
        req_id = str(req.get("id", "unknown"))
        if req.get("tenant") != tenant or req.get("scope") != f"tenant:{tenant}":
            gaps.append({"id": req_id, "reason": "foreign_scope_blocked"})
            continue
        if req.get("session") != session:
            gaps.append({"id": req_id, "reason": "session_mismatch"})
            continue
        ts = req.get("event_us")
        if isinstance(ts, bool) or not isinstance(ts, int) or not (start_us <= ts <= min(end_us, as_of_us)):
            gaps.append({"id": req_id, "reason": "outside_urt_window"})
            continue
        allowed.append(req)

    results: list[dict[str, Any]] = []
    latencies_ms: list[float] = []
    total_bytes = 0
    total_cost = 0.0

    def _run(item: dict[str, Any]) -> tuple[dict[str, Any], float]:
        t0 = time.perf_counter()
        payload = fetcher(item)
        return payload, (time.perf_counter() - t0) * 1000.0

    pool = ThreadPoolExecutor(max_workers=max_concurrency)
    try:
        futures = [(str(item.get("id", "unknown")), pool.submit(_run, item)) for item in allowed]
        done, _ = wait([future for _, future in futures], timeout=deadline_s)
    finally:
        # Leaving a "with" block would wait for running fetches and ignore the deadline.
        pool.shutdown(wait=False, cancel_futures=True)

    for req_id, future in futures:
        if future not in done:
            gaps.append({"id": req_id, "reason": "deadline_exceeded"})
            continue
        try:
            payload, elapsed_ms = future.result()
            size, cost = int(payload.get("bytes", 0)), float(payload.get("cost_usd", 0.0))
        except Exception as exc:  # noqa: BLE001
            gaps.append({"id": req_id, "reason": f"fetch_error:{type(exc).__name__}"})
            continue
        latencies_ms.append(elapsed_ms)
        total_bytes += size
        total_cost += cost
        results.append({"id": req_id, "data": payload.get("data")})

    return {
        "schema": SCHEMA,
        "tenant": tenant,
        "session": session,
        "window": {"start_us": start_us, "end_us": end_us, "as_of_us": as_of_us},
        "status": "partial" if gaps else "complete",
        "results": results,
        "gaps": gaps,
        "telemetry": {
            "p95_ms": percentile(latencies_ms, 95),
            "total_bytes": total_bytes,
            "total_cost_usd": round(total_cost, 6),
            "network_mode": network_mode,
            "real_network_verified": False,
        },
    }
