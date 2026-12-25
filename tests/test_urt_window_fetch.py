"""Tests for bounded URT-window parallel fetcher, foreign-scope blocking, and gaps (UB-04)."""
from __future__ import annotations

import threading
import time

import pytest

from uribus.urt_window_fetch import fetch_urt_window_context


def test_blocks_foreign_scope_and_reports_partial_gaps_without_calling_fetcher() -> None:
    called: list[str] = []

    def fake_fetch(req: dict) -> dict:
        called.append(req["id"])
        if req["id"] == "slow":
            time.sleep(0.25)
        return {"data": {"ok": req["id"]}, "bytes": 120, "cost_usd": 0.001}

    requests = [
        {"id": "ok-1", "tenant": "acme", "scope": "tenant:acme", "session": "s1", "event_us": 100},
        {"id": "foreign", "tenant": "evil", "scope": "tenant:evil", "session": "s1", "event_us": 100},
        {"id": "wrong-session", "tenant": "acme", "scope": "tenant:acme", "session": "s2", "event_us": 100},
        {"id": "future", "tenant": "acme", "scope": "tenant:acme", "session": "s1", "event_us": 200},
        {"id": "slow", "tenant": "acme", "scope": "tenant:acme", "session": "s1", "event_us": 120},
    ]
    report = fetch_urt_window_context(
        requests,
        fake_fetch,
        tenant="acme",
        session="s1",
        start_us=50,
        end_us=150,
        as_of_us=130,
        deadline_s=0.05,
        max_concurrency=2,
    )
    assert "foreign" not in called
    assert "wrong-session" not in called
    assert "future" not in called
    assert "ok-1" in called
    assert report["status"] == "partial"
    reasons = {g["id"]: g["reason"] for g in report["gaps"]}
    assert reasons["foreign"] == "foreign_scope_blocked"
    assert reasons["wrong-session"] == "session_mismatch"
    assert reasons["future"] == "outside_urt_window"
    assert reasons["slow"] == "deadline_exceeded"
    assert report["telemetry"]["total_bytes"] == 120
    assert report["telemetry"]["real_network_verified"] is False


def _requests(count: int) -> list[dict]:
    return [{"id": f"r{i}", "tenant": "acme", "scope": "tenant:acme", "session": "s1", "event_us": 100} for i in range(count)]


def _fetch(requests: list[dict], fetcher, **options) -> dict:
    return fetch_urt_window_context(
        requests, fetcher, **{"tenant": "acme", "session": "s1", "start_us": 0, "end_us": 200, "as_of_us": 200, **options})


def test_returns_at_the_deadline_while_a_fetch_still_runs() -> None:
    lock, release, started = threading.Lock(), threading.Event(), []

    def fetcher(request: dict) -> dict:
        with lock:
            started.append(request["id"])
        if request["id"] != "r0":
            release.wait(10)
        return {"data": request["id"], "bytes": 1}

    before = time.monotonic()
    try:
        report = _fetch(_requests(6), fetcher, deadline_s=0.2, max_concurrency=2)
        assert time.monotonic() - before < 5
    finally:
        release.set()
    assert [row["id"] for row in report["results"]] == ["r0"]
    assert {gap["reason"] for gap in report["gaps"]} == {"deadline_exceeded"}
    assert len(report["gaps"]) == 5
    time.sleep(0.05)
    with lock:
        observed = sorted(started)
    assert observed == ["r0", "r1", "r2"], "waiting requests never start after the deadline"


def test_concurrency_limit_and_result_order() -> None:
    lock, active, peak = threading.Lock(), 0, 0

    def fetcher(request: dict) -> dict:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.01)
        with lock:
            active -= 1
        return {"data": request["id"], "bytes": 2, "cost_usd": 0.5}

    report = _fetch(_requests(12), fetcher, deadline_s=10, max_concurrency=3, network_mode="network")
    assert peak == 3
    assert [row["id"] for row in report["results"]] == [f"r{i}" for i in range(12)]
    assert (report["status"], report["telemetry"]["total_bytes"], report["telemetry"]["total_cost_usd"]) == ("complete", 24, 6.0)
    assert report["telemetry"]["network_mode"] == "network"


def test_a_broken_answer_is_a_gap_and_does_not_stop_the_others() -> None:
    answers = {"r0": {"bytes": "x"}, "r1": None, "r2": {"data": 1}}
    report = _fetch(_requests(3), lambda request: answers[request["id"]], deadline_s=10)
    assert [gap["reason"] for gap in report["gaps"]] == ["fetch_error:ValueError", "fetch_error:AttributeError"]
    assert [row["id"] for row in report["results"]] == ["r2"]
    assert _fetch([], lambda request: {})["status"] == "complete"


@pytest.mark.parametrize("options", [{"deadline_s": float("nan")}, {"deadline_s": 0}, {"max_concurrency": 0}, {"network_mode": "real"}])
def test_invalid_options(options: dict) -> None:
    with pytest.raises(ValueError):
        _fetch([], lambda request: {}, **options)
