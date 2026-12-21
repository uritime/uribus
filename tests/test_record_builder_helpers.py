"""Unit tests and AST complexity guards for uribus.record_builder helpers."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from uribus.record_builder import (
    _build_urt_envelope,
    _compute_record_event_id,
    _format_record_dsl,
    _normalize_record_kind,
    _normalize_record_refs,
    _resolve_record_stage,
    _resolve_record_summary,
    _resolve_record_timing,
)
from uribus.records import URIBUS_RECORD_SCHEMA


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


def test_build_record_helpers_keep_low_complexity() -> None:
    path = Path(__file__).resolve().parents[1] / "src" / "uribus" / "record_builder.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    funcs = {n.name: _ast_cc(n) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert funcs["build_record"] <= 6
    helpers = [
        "_normalize_record_kind",
        "_resolve_record_timing",
        "_resolve_record_stage",
        "_normalize_record_refs",
        "_compute_record_event_id",
        "_format_record_dsl",
        "_build_urt_envelope",
        "_resolve_record_summary",
    ]
    for name in helpers:
        assert funcs[name] <= 10, f"{name} exceeded CC budget: {funcs[name]}"


def test_normalize_kind_timing_and_stage() -> None:
    assert _normalize_record_kind("Plan", URIBUS_RECORD_SCHEMA) == "intent"
    assert _normalize_record_kind("Flow", URIBUS_RECORD_SCHEMA) == "template"
    with pytest.raises(ValueError, match="Unsupported record schema"):
        _normalize_record_kind("log", "bad.schema")
    with pytest.raises(ValueError, match="Unsupported UriBus kind"):
        _normalize_record_kind("unknown", URIBUS_RECORD_SCHEMA)

    at_us, anchor = _resolve_record_timing("log", 1_700_000_000_000_000, None)
    assert at_us == 1_700_000_000_000_000 and anchor is None
    assert _resolve_record_timing("intent", 10, "plan")[1] == "plan"

    assert _resolve_record_stage("trigger", "fired", None) == "fired"
    assert _resolve_record_stage("log", "started", None) == "started"
    assert _resolve_record_stage("contract", "active", None) == "ratified"
    assert _resolve_record_stage("contract", "revoked", None) == "completed"
    assert _resolve_record_stage("log", "succeeded", "verified") == "verified"


def test_refs_event_id_dsl_envelope_and_summary() -> None:
    in_refs, out_refs = _normalize_record_refs(["urn:a"], ["urn:b"], True)
    assert in_refs[0]["planned"] is True and out_refs[0]["urn"] == "urn:b"

    assert _compute_record_event_id("log", "proc://x", 10, None, None, "succeeded", "evt-custom") == "evt-custom"
    eid1 = _compute_record_event_id("log", "proc://x", 10, "r1", "c1", "succeeded", None)
    eid2 = _compute_record_event_id("log", "proc://x", 10, "r1", "c1", "succeeded", None)
    assert eid1.startswith("evt-") and eid1 == eid2

    dsl = _format_record_dsl("LOG", "2026-01-01T00:00:00Z", "anc", "proc://x", in_refs, out_refs, "succeeded", "")
    assert "anchor=anc" in dsl and "URN_IN(urn:a)" in dsl and "URN_OUT(urn:b)" in dsl

    env_rel = _build_urt_envelope("2026-01-01T00:00:00Z", 10, "anc")
    assert env_rel["kind"] == "relative" and env_rel["anchor"] == "anc"
    env_inst = _build_urt_envelope("2026-01-01T00:00:00Z", 10, None)
    assert env_inst["kind"] == "instant"

    assert _resolve_record_summary("hello sec", lambda s: s.replace("sec", "***"), None, "LOG", "proc://x") == "hello ***"
    assert _resolve_record_summary("", None, "ctr-1", "CONTRACT", "proc://x") == "CONTRACT ctr-1"
    assert _resolve_record_summary("", None, None, "LOG", "proc://x") == "LOG proc://x"
