"""Unit tests and AST cyclomatic-complexity guards for uribus.hil helpers."""

from __future__ import annotations

import ast
from pathlib import Path

from uribus.hil import (
    _index_hil_records,
    _project_custody_view,
    _project_hil_event,
    _resolve_event_urt_at,
    _resolve_hil_actor,
    _resolve_hil_field,
    _resolve_step_key,
    _summarize_hil_flags,
    _update_pending_steps,
)
from uribus.time import format_us


def _ast_cc(node: ast.FunctionDef) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp, ast.comprehension),
        ):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
        elif isinstance(child, ast.Match):
            score += len(child.cases)
    return score


def test_hil_actor_timeline_helpers_keep_low_complexity() -> None:
    hil_path = Path(__file__).resolve().parents[1] / "src" / "uribus" / "hil.py"
    tree = ast.parse(hil_path.read_text(encoding="utf-8"))
    funcs = {n.name: _ast_cc(n) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert funcs["hil_actor_timeline"] <= 6
    expected_helpers = [
        "_index_hil_records",
        "_resolve_hil_actor",
        "_resolve_hil_field",
        "_resolve_step_key",
        "_update_pending_steps",
        "_project_custody_view",
        "_resolve_event_urt_at",
        "_project_hil_event",
        "_summarize_hil_flags",
    ]
    for name in expected_helpers:
        assert funcs[name] <= 10, f"{name} exceeded CC budget: {funcs[name]}"


def test_index_hil_records_filters_and_preserves_tie_order() -> None:
    rows = [
        {"event_id": "e1", "run_id": "r1", "at_us": 200, "uri": "proc://a"},
        {"event_id": "e2", "run_id": "r2", "at_us": 100, "uri": "proc://b"},
        {"event_id": "e3", "run_id": "r1", "uri": "proc://c"},
        {"event_id": "e4", "run_id": "r1", "at_us": 200, "uri": "proc://d"},
    ]
    indexed = _index_hil_records(rows, "r1")
    assert [(at_us, idx, rec["event_id"]) for at_us, idx, rec in indexed] == [
        (0, 2, "e3"),
        (200, 0, "e1"),
        (200, 3, "e4"),
    ]


def test_resolve_hil_actor_and_fields() -> None:
    assert _resolve_hil_actor({}) == "unknown"
    assert _resolve_hil_actor({"actor": None}) == "unknown"
    assert _resolve_hil_actor({"actor": "   "}) == "unknown"
    assert _resolve_hil_actor({"actor": " human:tom "}) == "human:tom"

    assert _resolve_hil_field({"hil_status": " Approved "}, {"status": "started"}, "hil_status", "status") == "approved"
    assert _resolve_hil_field({}, {"status": " DEPLOYED "}, "hil_status", "status") == "deployed"
    assert _resolve_hil_field({}, {}, "hil_stage", "stage") == ""


def test_resolve_step_key_preserves_zero_and_uri_fallback() -> None:
    assert _resolve_step_key({"step_id": 0}, {"uri": "proc://ignored"}) == (0, "0")
    assert _resolve_step_key({}, {"uri": "proc://step/1"}) == (None, "proc://step/1")
    assert _resolve_step_key({}, {}) == (None, "")


def test_update_pending_steps_transitions() -> None:
    pending: dict[str, bool] = {}
    _update_pending_steps(pending, "s1", "awaiting_human", "dispatched")
    assert pending["s1"] is True
    _update_pending_steps(pending, "s1", "started", "dispatched")
    assert pending["s1"] is True
    _update_pending_steps(pending, "s1", "approved", "dispatched")
    assert pending["s1"] is False

    _update_pending_steps(pending, "s2", "planned", "awaiting_human")
    assert pending["s2"] is True
    _update_pending_steps(pending, "s2", "succeeded", "verified")
    assert pending["s2"] is False

    for terminal in ("rejected", "failed", "canceled", "deployed"):
        _update_pending_steps(pending, "s3", "awaiting_human", "")
        _update_pending_steps(pending, "s3", terminal, "")
        assert pending["s3"] is False


def test_project_custody_view_and_urt_at() -> None:
    assert _project_custody_view({"custody": "invalid"}) == {
        "commissioned_by": None,
        "executed_by": None,
        "delegation_chain": [],
    }
    chain_src = ("agent:a", "human:b")
    projected = _project_custody_view({"custody": {"commissioned_by": "agent:a", "delegation_chain": chain_src}})
    assert projected == {
        "commissioned_by": "agent:a",
        "executed_by": None,
        "delegation_chain": ["agent:a", "human:b"],
    }

    assert _resolve_event_urt_at({"urt_at": "custom-ts"}, 500) == "custom-ts"
    assert _resolve_event_urt_at({}, 500) == format_us(500)
    assert _resolve_event_urt_at({}, 0) is None


def test_project_hil_event_and_summarize_flags() -> None:
    ev = _project_hil_event(
        {
            "event_id": "evt-1",
            "uri": {"raw": "proc://x"},
            "uri_raw": "proc://x",
            "kind": "log",
            "summary": "ok",
        },
        at_us=100,
        meta={"request_id": "req-1", "receipt_id": "rcpt-1"},
        actor="verifier:probe",
        status="succeeded",
        stage="verified",
        step_id=0,
    )
    assert ev["uri"] == "proc://x"
    assert ev["actor_kind"] == "verifier"
    assert ev["step_id"] == 0
    assert ev["request_id"] == "req-1"
    assert ev["receipt_id"] == "rcpt-1"

    assert _summarize_hil_flags(
        [{"status": "succeeded", "stage": "deployed"}],
        {"s1": True},
    ) == (True, False, True)
    assert _summarize_hil_flags([ev], {"s1": False}) == (False, True, False)
