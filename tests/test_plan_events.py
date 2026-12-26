"""Typed plan events: replay, paging and what cannot close a gap."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from uribus.plan_events import (
    PlanEventError,
    PlanProjection,
    build_plan_event,
    commit_plan_checkpoint,
    restore_plan_projection,
    validate_plan_event,
)
from uribus.records import read_records, write_jsonl
from uribus.subscriptions import DurableSubscriptionStore, SubscriptionError

SCOPE = "scope://github.com/uritime/uribus"
GAP = "urn:uritime:gap:pilot"
A, B = "a" * 40, "b" * 40


def event(kind, key, subject=GAP, scope=SCOPE, at_us=1_000_000, actor="urn:example:agent:1", **data):
    return build_plan_event(kind, scope=scope, subject=subject, actor=actor, idempotency_key=key, data=data, at_us=at_us)


def opened(key="open", subject=GAP, context="Pilot adoption"):
    return event("plan.gap.opened", key, subject, context=context, criterion="The gate passes")


def evidence(name, revision=A, result="met", **changes):
    data = {"gap": GAP, "context": "Pilot adoption", "criterion": "The gate passes", "source_revision": revision,
            "digest": "sha256:" + "0" * 64, "result": result, "verified_by": "urn:example:validator:1", **changes}
    return event("plan.evidence.recorded", name, "urn:example:evidence:" + name, **data)


def move(kind, key, proof, revision, source_revision=A):
    return event(f"plan.gap.{kind}", key, evidence="urn:example:evidence:" + proof, source_revision=source_revision, revision=revision)


def priority(key, value, revision, task="urn:example:task:1"):
    return event("plan.priority.changed", key, task, priority=value, revision=revision)


def project(*records):
    projection = PlanProjection(SCOPE)
    return projection, [projection.apply(record) for record in records]


def test_gap_can_close_reopen_and_close_again():
    projection, outcomes = project(
        opened(), evidence("e1"), move("resolved", "r1", "e1", 1),
        evidence("e2", B, "invalidated"), move("reopened", "o1", "e2", 2, B),
        evidence("e3", B), move("resolved", "r2", "e3", 3, B))
    assert outcomes == ["applied"] * 7
    gap = projection.to_dict()["gaps"][GAP]
    assert (gap["state"], gap["revision"], gap["source_revision"]) == ("resolved", 4, B)


@pytest.mark.parametrize("reason, before, attempt", [
    ("evidence_for_other_revision", [evidence("e", B)], move("resolved", "r", "e", 1, A)),
    ("stale_revision", [evidence("e")], move("resolved", "r", "e", 0)),
    ("stale_revision", [evidence("e")], move("resolved", "r", "e", 2)),
    ("missing_evidence", [], move("resolved", "r", "e", 1)),
    ("evidence_for_other_gap", [evidence("e", context="Fleet adoption")], move("resolved", "r", "e", 1)),
    ("evidence_for_other_gap", [evidence("e", criterion="It looks fine")], move("resolved", "r", "e", 1)),
    ("evidence_for_other_gap", [evidence("e", gap=GAP + "-2")], move("resolved", "r", "e", 1)),
    ("evidence_does_not_support", [evidence("e", result="not_met")], move("resolved", "r", "e", 1)),
    ("wrong_state", [evidence("e", result="not_met")], move("reopened", "r", "e", 1)),
])
def test_what_cannot_change_a_gap(reason, before, attempt):
    projection, outcomes = project(opened(), *before)
    assert set(outcomes) == {"applied"}
    state = projection.to_dict()
    assert projection.apply(attempt) == "rejected:" + reason
    assert projection.to_dict() == state


def test_evidence_from_before_the_last_transition_does_not_count():
    assert project(evidence("e"), opened(), move("resolved", "r", "e", 1))[1][-1] == "rejected:evidence_too_old"
    records = [opened(), evidence("e1"), move("resolved", "r1", "e1", 1), evidence("e2", result="not_met"),
               move("reopened", "o1", "e2", 2), move("resolved", "r2", "e1", 3)]
    assert project(*records)[1][-1] == "rejected:evidence_too_old"


def test_first_priority_change_wins_and_replay_changes_nothing():
    projection, outcomes = project(priority("a", "high", 0), priority("b", "low", 0), priority("a", "high", 0), priority("c", "low", 1))
    assert outcomes == ["applied", "rejected:stale_revision", "duplicate", "applied"]
    assert projection.to_dict()["priorities"]["urn:example:task:1"]["revision"] == 2


def test_one_key_cannot_carry_two_changes():
    projection, outcomes = project(priority("a", "high", 0), priority("a", "low", 0))
    assert outcomes == ["applied", "rejected:idempotency_conflict"]
    assert projection.priorities["urn:example:task:1"]["priority"] == "high"


def test_foreign_scope_and_other_records_are_ignored():
    foreign = event("plan.priority.changed", "x", "urn:example:task:1", scope=SCOPE + "/other", priority="high", revision=0)
    assert project(foreign, {"metadata": None}, {}, {"metadata": {"plan_event": None}})[1] == ["ignored"] * 4


def test_changed_record_is_rejected():
    other_id = {**opened(), "event_id": "plan-" + "0" * 64}
    unknown = json.loads(json.dumps(opened()))
    unknown["metadata"]["plan_event"]["data"]["note"] = "x"
    assert project(other_id, unknown)[1] == ["rejected:event_id_mismatch", "rejected:invalid_event"]


@pytest.mark.parametrize("change", [
    {"context": "line one\nline two"}, {"context": "x" * 401}, {"context": " "}, {"criterion": "Bearer abcdef"},
    {"criterion": "https://user:pass@example.com"}, {"criterion": None},
])
def test_secrets_and_session_text_are_refused(change):
    with pytest.raises(PlanEventError):
        event("plan.gap.opened", "k", **{"context": "c", "criterion": "x", **change})


@pytest.mark.parametrize("build", [
    lambda: event("plan.gap.closed", "k"),
    lambda: event("plan.gap.opened", "k", "urn:example:gap", context="c", criterion="x"),
    lambda: event("plan.gap.opened", "k", scope="github.com/uritime/uribus", context="c", criterion="x"),
    lambda: event("plan.gap.opened", "k", context="c", criterion="x", transcript="hello"),
    lambda: event("plan.gap.opened", "", context="c", criterion="x"),
    lambda: event("plan.gap.opened", "k", actor="tom", context="c", criterion="x"),
    lambda: priority("k", "urgent", 0),
    lambda: priority("k", "high", True),
    lambda: priority("k", "high", -1),
    lambda: evidence("e", verified_by="urn:example:agent:1"),
    lambda: evidence("e", result="maybe"),
    lambda: evidence("e", revision="main"),
    lambda: evidence("e", digest="0" * 64),
    lambda: validate_plan_event([]),
])
def test_malformed_events(build):
    with pytest.raises(PlanEventError):
        build()


def test_stream_of_1500_events_in_pages_with_a_crash(tmp_path):
    """The real JSONL file and cursor: a page is delivered twice and nothing is applied twice."""
    records = [opened(), evidence("e1"), move("resolved", "r1", "e1", 1)]
    records += [priority(f"p{n}", ("high", "low")[n % 2], n // 100, f"urn:example:task:{n % 100}") for n in range(1500)]
    path = tmp_path / "plan.jsonl"
    write_jsonl(path, records)
    write_jsonl(path, records[:50])  # a producer sends its first records again

    projection, outcomes, pages = PlanProjection(SCOPE), [], 0
    store_path = tmp_path / "cursors.sqlite"
    with DurableSubscriptionStore(store_path) as store:
        store.register("projector", "plan")
    while True:
        with DurableSubscriptionStore(store_path) as store:  # every page after a restart
            page = store.fetch("projector", "plan", read_records([path]), limit=100)
            if not page:
                break
            outcomes += [projection.apply(record) for record in page]
            pages += 1
            if pages == 5:
                store.resume("projector", "plan")  # stopped before the acknowledgement
                continue
            store.ack("projector", "plan", store.cursor("projector", "plan").delivered_position)

    assert pages == 17
    assert outcomes.count("applied") == len(records) == 1503
    assert outcomes.count("duplicate") == len(outcomes) - 1503 == 150
    expected, _ = project(*records)
    assert projection.to_dict() == expected.to_dict()
    assert {p["revision"] for p in projection.priorities.values()} == {15}


def test_separate_process_restart_restores_atomic_checkpoint(tmp_path):
    """Two separate Python processes share only the JSONL log and SQLite store."""
    records = [opened(), evidence("e1"), move("resolved", "r1", "e1", 1)]
    records += [priority(f"p{n}", ("high", "low")[n % 2], n // 100, f"urn:example:task:{n % 100}") for n in range(1500)]
    path = tmp_path / "plan.jsonl"
    store_path = tmp_path / "cursors.sqlite"
    write_jsonl(path, records)

    worker = (
        "import json, sys\n"
        "from pathlib import Path\n"
        "from uribus.plan_events import commit_plan_checkpoint, restore_plan_projection\n"
        "from uribus.records import read_records\n"
        "from uribus.subscriptions import DurableSubscriptionStore\n"
        "mode, log_path, db_path, scope = sys.argv[1:5]\n"
        "with DurableSubscriptionStore(db_path) as store:\n"
        "    if mode == 'part1':\n"
        "        store.register('projector', 'plan')\n"
        "        projection, _ = restore_plan_projection(store, 'projector', 'plan', scope)\n"
        "        for idx in range(5):\n"
        "            page = store.fetch('projector', 'plan', read_records([Path(log_path)]), limit=100)\n"
        "            for record in page:\n"
        "                projection.apply(record)\n"
        "            if idx < 4:\n"
        "                commit_plan_checkpoint(store, 'projector', 'plan', store.cursor('projector', 'plan').delivered_position, projection)\n"
        "        # Simulate crash after page 5 fetch, before ack/snapshot commit.\n"
        "    else:\n"
        "        projection, cursor = restore_plan_projection(store, 'projector', 'plan', scope)\n"
        "        assert cursor.acked_position == 399, cursor\n"
        "        assert len(projection._seen) == 400, len(projection._seen)\n"
        "        store.resume('projector', 'plan')\n"
        "        outcomes = []\n"
        "        while True:\n"
        "            page = store.fetch('projector', 'plan', read_records([Path(log_path)]), limit=100)\n"
        "            if not page:\n"
        "                break\n"
        "            outcomes.extend(projection.apply(record) for record in page)\n"
        "            commit_plan_checkpoint(store, 'projector', 'plan', store.cursor('projector', 'plan').delivered_position, projection)\n"
        "        print(json.dumps({'applied': outcomes.count('applied'), 'duplicate': outcomes.count('duplicate'), 'state': projection.to_dict()}))\n"
    )
    subprocess.run([sys.executable, "-c", worker, "part1", str(path), str(store_path), SCOPE], check=True)
    result = subprocess.run(
        [sys.executable, "-c", worker, "part2", str(path), str(store_path), SCOPE],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    expected, _ = project(*records)
    assert payload["applied"] == 1103
    assert payload["duplicate"] == 0
    assert payload["state"] == expected.to_dict()
    assert payload["state"]["gaps"][GAP]["state"] == "resolved"
    assert {p["revision"] for p in payload["state"]["priorities"].values()} == {15}


def test_atomic_checkpoint_fail_closed_and_rewind(tmp_path):
    records = [opened(), evidence("e1"), move("resolved", "r1", "e1", 1)]
    path = tmp_path / "plan.jsonl"
    store_path = tmp_path / "cursors.sqlite"
    write_jsonl(path, records)

    with DurableSubscriptionStore(store_path) as store:
        store.register("projector", "plan")
        page = store.fetch("projector", "plan", read_records([path]), limit=2)
        projection = PlanProjection(SCOPE)
        for record in page:
            projection.apply(record)
        # Cursor without snapshot fails closed on restore.
        store.ack("projector", "plan", 0)
        with pytest.raises(PlanEventError, match="snapshot missing"):
            restore_plan_projection(store, "projector", "plan", SCOPE)
        # Committing beyond delivered_position rolls back atomically.
        with pytest.raises(SubscriptionError):
            commit_plan_checkpoint(store, "projector", "plan", 2, projection)
        assert store.cursor("projector", "plan").acked_position == 0
        assert store.load_state("projector", "plan") is None
        # Valid atomic checkpoint restores exact projection.
        commit_plan_checkpoint(store, "projector", "plan", 1, projection)
        restored, cursor = restore_plan_projection(store, "projector", "plan", SCOPE)
        assert cursor.acked_position == 1
        assert restored.to_dict() == projection.to_dict()
        # Wrong scope fails closed.
        with pytest.raises(PlanEventError, match="scope mismatch"):
            restore_plan_projection(store, "projector", "plan", SCOPE + "/other")
        # Tampered snapshot state fails closed.
        snap = projection.to_snapshot(acked_position=1)
        snap["state"]["gaps"][GAP]["state"] = "resolved"
        with pytest.raises(PlanEventError, match="state mismatch"):
            PlanProjection.from_snapshot(snap, expected_scope=SCOPE)
        # Rewind clears saved snapshot so replay starts clean.
        store.rewind("projector", "plan", 0)
        assert store.load_state("projector", "plan") is None
        empty, rewound = restore_plan_projection(store, "projector", "plan", SCOPE)
        assert rewound.acked_position == -1
        assert empty.to_dict()["gaps"] == {}
