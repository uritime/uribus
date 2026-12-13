"""Tests for HiL deployed status, custody normalization, and actor timeline projection."""

from __future__ import annotations

import pytest

from uribus.hil import (
    HIL_STAGES,
    HIL_STATUSES,
    HIL_TIMELINE_SCHEMA,
    build_hil_record,
    hil_actor_timeline,
)
from uribus.records import normalize_record


def test_build_hil_record_validates_canonical_actor_and_sets_stage_custody() -> None:
    with pytest.raises(ValueError, match="Invalid canonical actor"):
        build_hil_record(uri="proc://cotutorial/step/run1/s1", status="awaiting_human", actor="cotutorial")

    rec = build_hil_record(
        uri="proc://cotutorial/step/run1/step-8",
        status="deployed",
        actor="executor:cotutorial-shell",
        custody={
            "commissioned_by": "agent:antigravity",
            "delegation_chain": ["agent:antigravity", "human:pa:308a75"],
        },
        run_id="run_1",
        step_id="step-8",
        request_id="dec_0123456789abcdef",
        receipt_id="rcpt_tm_fedcba9876543210",
        causation_id="evt-start",
        summary="Restarted heyasa user units",
        at_us=1_700_000_000_000_000,
    )
    assert rec["status"] == "deployed"
    assert rec["stage"] == "deployed"
    assert rec["actor"] == "executor:cotutorial-shell"
    assert rec["actor_kind"] == "executor"
    assert rec["owner_principal"] == "agent:antigravity"
    assert rec["custody"] == {
        "commissioned_by": "agent:antigravity",
        "delegation_chain": ["agent:antigravity", "human:pa:308a75"],
        "executed_by": "executor:cotutorial-shell",
        "recipients": [],
    }
    assert rec["metadata"]["step_id"] == "step-8"
    assert rec["metadata"]["request_id"] == "dec_0123456789abcdef"
    assert rec["metadata"]["receipt_id"] == "rcpt_tm_fedcba9876543210"
    assert {"awaiting_human", "approved", "rejected", "deployed"} == HIL_STATUSES
    assert {"awaiting_human", "human_decided", "dispatched", "deployed", "verified"} == HIL_STAGES


def test_hil_actor_timeline_tracks_chronological_actors_and_deployed_flag() -> None:
    t0 = build_hil_record(
        kind="intent",
        uri="proc://cotutorial/step/run1/step-8",
        status="planned",
        stage="commissioned",
        actor="agent:antigravity",
        run_id="run_1",
        step_id="step-8",
        at_us=100,
        summary="Plan restart step",
    )
    t1 = build_hil_record(
        uri="proc://cotutorial/step/run1/step-8",
        status="awaiting_human",
        actor="service:cotutorial",
        run_id="run_1",
        step_id="step-8",
        request_id="dec_0123456789abcdef",
        causation_id=t0["event_id"],
        at_us=200,
        summary="Awaiting owner approval",
    )

    pending_view = hil_actor_timeline([t1, t0], run_id="run_1")
    assert pending_view["schema"] == HIL_TIMELINE_SCHEMA
    assert pending_view["awaiting_human"] is True
    assert pending_view["deployed"] is False
    assert pending_view["verified"] is False
    assert pending_view["actors_observed"] == ["agent:antigravity", "service:cotutorial"]

    t2 = build_hil_record(
        uri="proc://cotutorial/step/run1/step-8",
        status="approved",
        actor="human:pa:308a75",
        run_id="run_1",
        step_id="step-8",
        request_id="dec_0123456789abcdef",
        receipt_id="rcpt_tm_1111222233334444",
        causation_id=t1["event_id"],
        custody={"commissioned_by": "agent:antigravity", "delegation_chain": ["agent:antigravity", "human:pa:308a75"]},
        at_us=300,
    )
    t3 = build_hil_record(
        uri="shell://local/exec",
        status="started",
        actor="executor:cotutorial-shell",
        run_id="run_1",
        step_id="step-8",
        causation_id=t2["event_id"],
        at_us=400,
    )
    t4 = build_hil_record(
        uri="shell://local/exec",
        status="deployed",
        actor="executor:cotutorial-shell",
        run_id="run_1",
        step_id="step-8",
        causation_id=t3["event_id"],
        at_us=500,
    )
    t5 = build_hil_record(
        uri="proc://cotutorial/verify/run1/step-8",
        status="succeeded",
        stage="verified",
        actor="verifier:cotutorial-probe",
        run_id="run_1",
        step_id="step-8",
        causation_id=t4["event_id"],
        at_us=600,
    )
    other = build_hil_record(
        uri="proc://cotutorial/step/other/s1",
        status="awaiting_human",
        actor="service:other",
        run_id="run_other",
        at_us=700,
    )

    view = hil_actor_timeline([t5, t2, other, t4, t0, t3, t1], run_id="run_1")
    assert view["deployed"] is True
    assert view["verified"] is True
    assert view["awaiting_human"] is False
    assert view["event_count"] == 6
    assert view["actors_observed"] == [
        "agent:antigravity",
        "service:cotutorial",
        "human:pa:308a75",
        "executor:cotutorial-shell",
        "verifier:cotutorial-probe",
    ]
    assert [ev["status"] for ev in view["events"]] == [
        "planned",
        "awaiting_human",
        "approved",
        "started",
        "deployed",
        "succeeded",
    ]
    assert normalize_record(t4)["actor_kind"] == "executor"
