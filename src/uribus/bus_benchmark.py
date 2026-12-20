"""Deterministic URIBus call benchmark and baseline comparison (BUS-016)."""
from __future__ import annotations

import math
from pathlib import Path
import resource
import tempfile
import time
from typing import Any, Mapping, Sequence

from urtlog import InMemoryUriTransport, UriBus, UrtLogStore

SCHEMA = "uritime.uribus.bus-benchmark/v1"
COMPARISON_SCHEMA = "uritime.uribus.bus-benchmark-comparison/v1"


def percentile(values: Sequence[float], p: float) -> float | None:
    if isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(float(p)) or not 0 <= float(p) <= 100:
        raise ValueError("p must be a finite number between 0 and 100")
    data = sorted(float(value) for value in values)
    if not data:
        return None
    if len(data) == 1:
        return data[0]
    rank = (len(data) - 1) * (float(p) / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return data[low]
    fraction = rank - low
    return data[low] + (data[high] - data[low]) * fraction


def _summary(values: Sequence[float]) -> dict[str, float | None]:
    return {"p50": percentile(values, 50), "p95": percentile(values, 95), "p99": percentile(values, 99)}


def _disk_bytes(root: Path) -> int:
    total = 0
    for path in root.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except OSError:
                continue
    return total


def _positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{label} must be a positive integer")
    return value


def _nonnegative(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) < 0:
        raise ValueError(f"{label} must be a finite non-negative number")
    return float(value)


def run_bus_benchmark(
    *,
    calls: int = 100,
    state_dir: str | Path | None = None,
    handler_delay_s: float = 0.0,
    slow_consumer_messages: int = 0,
    slow_consumer_delay_s: float = 0.0,
    keep: bool = False,
) -> dict[str, Any]:
    calls = _positive_int(calls, "calls")
    handler_delay_s = _nonnegative(handler_delay_s, "handler_delay_s")
    slow_consumer_delay_s = _nonnegative(slow_consumer_delay_s, "slow_consumer_delay_s")
    if isinstance(slow_consumer_messages, bool) or not isinstance(slow_consumer_messages, int) or slow_consumer_messages < 0:
        raise ValueError("slow_consumer_messages must be a non-negative integer")
    base_dir = Path(state_dir) if state_dir is not None else None
    temp_dir = None
    if base_dir is None:
        temp_dir = tempfile.TemporaryDirectory(prefix="uribus-bus-bench-")
        target = Path(temp_dir.name)
    else:
        target = base_dir
        target.mkdir(parents=True, exist_ok=True)
    uri = "proc://bench/echo/run"

    def handler(arguments, _envelope):
        if handler_delay_s:
            time.sleep(handler_delay_s)
        return {"echo": arguments.get("value")}

    latencies: list[float] = []
    replay_verified = False
    restart_replay_ms = 0.0
    slow_consumer_ms = 0.0
    try:
        store = UrtLogStore(target)
        bus = UriBus(store)
        bus.register_handler(uri, handler, allowed_roles=("bench",))
        try:
            total_started = time.perf_counter()
            for index in range(calls):
                t0 = time.perf_counter()
                receipt = bus.call(
                    uri,
                    {"value": index},
                    actor="bench",
                    roles=("bench",),
                    idempotency_key=f"bench-{index}",
                )
                latencies.append((time.perf_counter() - t0) * 1000.0)
                if receipt.get("result") != {"echo": index}:
                    raise RuntimeError("benchmark call returned unexpected result")
            elapsed = max(time.perf_counter() - total_started, 1e-9)
        finally:
            bus.close()
            store.close()
        disk_bytes = _disk_bytes(target)
        restarted_store = UrtLogStore(target)
        restarted_bus = UriBus(restarted_store)
        restarted_bus.register_handler(uri, handler, allowed_roles=("bench",))
        try:
            t0 = time.perf_counter()
            replay_receipt = restarted_bus.call(
                uri,
                {"value": calls - 1},
                actor="bench",
                roles=("bench",),
                idempotency_key=f"bench-{calls - 1}",
            )
            restart_replay_ms = (time.perf_counter() - t0) * 1000.0
            replay_verified = bool(replay_receipt.get("replayed")) and replay_receipt.get("result") == {"echo": calls - 1}
        finally:
            restarted_bus.close()
            restarted_store.close()
        if slow_consumer_messages:
            transport = InMemoryUriTransport()
            transport.subscribe(
                "bench.slow.subject",
                lambda _subject, _message: time.sleep(slow_consumer_delay_s),
            )
            started = time.perf_counter()
            for _ in range(slow_consumer_messages):
                transport.publish("bench.slow.subject", {"n": 1})
            slow_consumer_ms = (time.perf_counter() - started) * 1000.0
    finally:
        if temp_dir is not None and not keep:
            temp_dir.cleanup()
    return {
        "schema": SCHEMA,
        "calls": calls,
        "handler_delay_s": handler_delay_s,
        "call_ms": _summary(latencies),
        "throughput_per_s": calls / elapsed,
        "restart_replay_ms": restart_replay_ms,
        "replay_verified": replay_verified,
        "slow_consumer_messages": slow_consumer_messages,
        "slow_consumer_delay_s": slow_consumer_delay_s,
        "slow_consumer_ms": slow_consumer_ms,
        "maxrss_kb": int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),
        "disk_bytes": disk_bytes,
    }


def _metric(value: Mapping[str, Any], path: str) -> float:
    current: Any = value
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            raise ValueError(f"benchmark is missing metric {path}")
        current = current[part]
    if isinstance(current, bool) or not isinstance(current, (int, float)) or not math.isfinite(float(current)):
        raise ValueError(f"metric {path} must be a finite number")
    return float(current)


def compare_bus_benchmarks(baseline: Mapping[str, Any], candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Compute deterministic candidate/baseline ratios for key bus metrics."""
    if not isinstance(baseline, Mapping) or not isinstance(candidate, Mapping):
        raise ValueError("benchmark reports must be mappings")
    metrics: dict[str, dict[str, Any]] = {}
    for name in ("call_ms.p50", "call_ms.p95", "call_ms.p99", "throughput_per_s", "restart_replay_ms", "maxrss_kb", "disk_bytes"):
        base_value = _metric(baseline, name)
        cand_value = _metric(candidate, name)
        ratio = None if base_value == 0 else cand_value / base_value
        better = None
        if ratio is not None:
            better = ratio >= 1.0 if name == "throughput_per_s" else ratio <= 1.0
        metrics[name] = {"baseline": base_value, "candidate": cand_value, "ratio": ratio, "better_or_equal": better}
    return {
        "schema": COMPARISON_SCHEMA,
        "baseline_schema": baseline.get("schema"),
        "candidate_schema": candidate.get("schema"),
        "metrics": metrics,
    }


__all__ = [
    "COMPARISON_SCHEMA",
    "SCHEMA",
    "compare_bus_benchmarks",
    "percentile",
    "run_bus_benchmark",
]
