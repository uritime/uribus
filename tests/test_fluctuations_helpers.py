"""Unit tests and AST complexity guards for uribus.fluctuations helpers."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

from uribus.fluctuations import (
    _accumulate_stream_record,
    _compute_window_rates,
    _record_matches_stream_filter,
)


def _ast_cc(node: ast.FunctionDef) -> int:
    score = 1
    types = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.ExceptHandler,
        ast.With,
        ast.AsyncWith,
        ast.IfExp,
        ast.comprehension,
    )
    for child in ast.walk(node):
        if isinstance(child, types):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += len(child.values) - 1
        elif isinstance(child, ast.Match):
            score += len(child.cases)
    return score


def test_analyze_stream_fluctuations_helpers_keep_low_complexity() -> None:
    path = Path(__file__).resolve().parents[1] / "src" / "uribus" / "fluctuations.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    funcs = {n.name: _ast_cc(n) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert funcs["analyze_stream_fluctuations"] <= 5
    for name in (
        "_record_matches_stream_filter",
        "_accumulate_stream_record",
        "_compute_window_rates",
    ):
        assert funcs[name] <= 10, f"{name} exceeded CC budget: {funcs[name]}"


def test_record_matches_stream_filter() -> None:
    base = {"scope_uri": "scope://ops/prod/a", "event_type": "urtlog.event", "at_us": 2000}
    assert _record_matches_stream_filter(base, scope_prefix="scope://other", event_type=None, long_cutoff=1000) is None
    assert _record_matches_stream_filter(base, scope_prefix=None, event_type="other", long_cutoff=1000) is None
    assert _record_matches_stream_filter(base, scope_prefix=None, event_type=None, long_cutoff=5000) is None
    assert _record_matches_stream_filter({"scope_uri": "scope://ops/prod/a"}, scope_prefix=None, event_type=None, long_cutoff=0) is None
    assert _record_matches_stream_filter(base, scope_prefix="scope://ops", event_type="urtlog.event", long_cutoff=1000) == 2000


def test_accumulate_and_compute_window_rates() -> None:
    stats = {
        "short_total": 0,
        "short_failed": 0,
        "long_total": 0,
        "long_failed": 0,
        "short_uris": Counter(),
        "short_failed_uris": Counter(),
        "long_failed_uris": Counter(),
        "drift_counts": Counter(),
    }
    assert _compute_window_rates(stats) == (0.0, 0.0, "", 0.0)

    _accumulate_stream_record(
        {"status": "FAILED", "uri_raw": "proc://a", "drift_fields": ["legacy"]},
        at_us=500,
        short_cutoff=1000,
        stats=stats,
    )
    _accumulate_stream_record(
        {"status": "succeeded", "uri": "proc://b"},
        at_us=1500,
        short_cutoff=1000,
        stats=stats,
    )
    assert stats["long_total"] == 2 and stats["long_failed"] == 1
    assert stats["short_total"] == 1 and stats["short_failed"] == 0
    assert stats["long_failed_uris"]["proc://a"] == 1
    assert stats["drift_counts"]["legacy"] == 1
    assert _compute_window_rates(stats) == (0.0, 0.5, "proc://b", 1.0)
