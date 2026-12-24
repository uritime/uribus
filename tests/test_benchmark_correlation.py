"""Regression tests for correlated benchmark attempt lifecycle on URIBus (UB-01)."""
from __future__ import annotations

from pathlib import Path

import pytest

from uribus.benchmark_correlation import (
    register_correlated_benchmark_handlers,
    run_correlated_attempt,
)
from urtlog import UriBus, UrtLogStore


def test_correlated_attempt_retry_produces_distinct_attempts_and_single_final(
    tmp_path: Path,
) -> None:
    def test_handler(args: dict, _env: object) -> dict:
        return {"attempt": args["attempt"], "score": 0.5 if args["attempt"] == 1 else 0.9}

    with UrtLogStore(tmp_path) as store:
        bus = UriBus(store)
        try:
            register_correlated_benchmark_handlers(bus, test_handler)
            first = run_correlated_attempt(
                bus,
                run_id="run-01",
                case_id="case-a",
                attempt=1,
                input_urn="urn:uribus:bench-input:case-a:v1",
                mark_final=True,
            )
            retry = run_correlated_attempt(
                bus,
                run_id="run-01",
                case_id="case-a",
                attempt=2,
                input_urn="urn:uribus:bench-input:case-a:v1",
                mark_final=True,
            )
            replay_first = run_correlated_attempt(
                bus,
                run_id="run-01",
                case_id="case-a",
                attempt=1,
                input_urn="urn:uribus:bench-input:case-a:v1",
                mark_final=True,
            )
        finally:
            bus.close()

    for rec in (first, retry):
        assert rec["run_id"] == "run-01"
        assert rec["case_id"] == "case-a"
        assert rec["input_urn"] == "urn:uribus:bench-input:case-a:v1"
        for stage in ("plan", "proposal", "test"):
            result = rec["stages"][stage]["result"]
            assert result["run_id"] == rec["run_id"]
            assert result["case_id"] == rec["case_id"]
            assert result["attempt"] == rec["attempt"]
            assert result["input_urn"] == rec["input_urn"]

    assert first["output_urn"] != retry["output_urn"]
    assert first["stages"]["test"]["result"]["outcome"]["score"] == 0.5
    assert retry["stages"]["test"]["result"]["outcome"]["score"] == 0.9
    assert first["final_deduplicated"] is False
    assert retry["final_deduplicated"] is True
    assert retry["stages"]["final"]["status"] == "already_finalized"
    assert retry["stages"]["final"]["duplicate_blocked"] is True
    assert replay_first["stages"]["final"]["replayed"] is True
    assert replay_first["stages"]["final"]["result"] == first["stages"]["final"]["result"]
    assert replay_first["stages"]["test"]["replayed"] is True


def test_rejects_invalid_attempt_and_non_urn_inputs(tmp_path: Path) -> None:
    with UrtLogStore(tmp_path) as store:
        bus = UriBus(store)
        try:
            register_correlated_benchmark_handlers(bus, lambda _a, _e: {"ok": True})
            with pytest.raises(ValueError):
                run_correlated_attempt(
                    bus,
                    run_id="run-01",
                    case_id="case-a",
                    attempt=0,
                    input_urn="urn:uribus:bench-input:case-a:v1",
                )
            with pytest.raises(ValueError):
                run_correlated_attempt(
                    bus,
                    run_id="run-01",
                    case_id="case-a",
                    attempt=1,
                    input_urn="https://example.test/not-a-urn",
                )
        finally:
            bus.close()
