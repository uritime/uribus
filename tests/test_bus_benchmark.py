"""BUS-016 call benchmark and baseline comparison regression tests."""
from __future__ import annotations

from pathlib import Path

import pytest

from uribus.bus_benchmark import (
    COMPARISON_SCHEMA,
    SCHEMA,
    compare_bus_benchmarks,
    percentile,
    run_bus_benchmark,
)


def test_percentile_and_bus_benchmark_small_run(tmp_path: Path):
    assert percentile([], 50) is None
    assert percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.5
    with pytest.raises(ValueError):
        percentile([1.0], 101)

    report = run_bus_benchmark(
        calls=8,
        state_dir=tmp_path / "bus-bench",
        slow_consumer_messages=2,
        slow_consumer_delay_s=0.0,
    )
    assert report["schema"] == SCHEMA
    assert report["calls"] == 8
    for key in ("p50", "p95", "p99"):
        assert report["call_ms"][key] is not None and report["call_ms"][key] >= 0.0
    assert report["throughput_per_s"] > 0.0
    assert report["restart_replay_ms"] >= 0.0
    assert report["replay_verified"] is True
    assert report["slow_consumer_messages"] == 2
    assert report["slow_consumer_ms"] >= 0.0
    assert report["maxrss_kb"] > 0
    assert report["disk_bytes"] > 0


def test_bus_benchmark_comparison_and_validation():
    baseline = {
        "schema": SCHEMA,
        "call_ms": {"p50": 2.0, "p95": 4.0, "p99": 5.0},
        "throughput_per_s": 100.0,
        "restart_replay_ms": 3.0,
        "maxrss_kb": 30000,
        "disk_bytes": 10000,
    }
    candidate = {
        "schema": SCHEMA,
        "call_ms": {"p50": 1.5, "p95": 4.5, "p99": 5.0},
        "throughput_per_s": 120.0,
        "restart_replay_ms": 3.5,
        "maxrss_kb": 31000,
        "disk_bytes": 10000,
    }
    comparison = compare_bus_benchmarks(baseline, candidate)
    assert comparison["schema"] == COMPARISON_SCHEMA
    assert comparison["metrics"]["call_ms.p50"]["ratio"] == 0.75
    assert comparison["metrics"]["call_ms.p50"]["better_or_equal"] is True
    assert comparison["metrics"]["call_ms.p95"]["better_or_equal"] is False
    assert comparison["metrics"]["throughput_per_s"]["better_or_equal"] is True
    assert comparison["metrics"]["restart_replay_ms"]["ratio"] == pytest.approx(3.5 / 3.0)

    with pytest.raises(ValueError):
        compare_bus_benchmarks({"schema": SCHEMA}, baseline)
    with pytest.raises(ValueError):
        run_bus_benchmark(calls=0)
    with pytest.raises(ValueError):
        run_bus_benchmark(calls=1, handler_delay_s=-1)
    with pytest.raises(ValueError):
        run_bus_benchmark(calls=1, slow_consumer_messages=-1)


def test_bus_benchmark_slow_consumer_delay_and_restart_replay_invariants(tmp_path: Path):
    report = run_bus_benchmark(
        calls=20,
        state_dir=tmp_path / "slow",
        slow_consumer_messages=5,
        slow_consumer_delay_s=0.005,
    )
    assert report["schema"] == SCHEMA
    assert report["calls"] == 20
    assert report["slow_consumer_messages"] == 5
    assert report["slow_consumer_ms"] >= 20.0
    assert report["replay_verified"] is True
    assert report["restart_replay_ms"] >= 0.0
    assert report["disk_bytes"] > 0

    identity = compare_bus_benchmarks(report, report)
    assert identity["schema"] == COMPARISON_SCHEMA
    for metric in identity["metrics"].values():
        assert metric["ratio"] == pytest.approx(1.0)
        assert metric["better_or_equal"] is True
