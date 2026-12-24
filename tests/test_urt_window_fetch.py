"""Tests for bounded URT-window parallel fetcher, foreign-scope blocking, and gaps (UB-04)."""
from __future__ import annotations

import time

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
