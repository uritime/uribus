"""BUS-008 deterministic retry policy and durable DLQ regression tests."""
from __future__ import annotations

from pathlib import Path

import pytest

from uribus.delivery import DeadLetterQueue, RetryBudget, RetryPolicy, evaluate_retry


def test_retry_policy_is_deterministic_and_bounded():
    policy = RetryPolicy(max_attempts=4, base_delay_s=0.5, max_delay_s=3.0, jitter_ratio=0.2, max_elapsed_s=10.0)
    first = [policy.delay_for_attempt(n, key="ticket-1") for n in range(1, 6)]
    second = [policy.delay_for_attempt(n, key="ticket-1") for n in range(1, 6)]
    assert first == second
    assert all(0.0 <= delay <= 3.0 for delay in first)
    assert policy.delay_for_attempt(1, key="ticket-1") != policy.delay_for_attempt(1, key="ticket-2")
    no_jitter = RetryPolicy(base_delay_s=0.5, max_delay_s=3.0, jitter_ratio=0.0)
    assert [no_jitter.delay_for_attempt(n) for n in (1, 2, 3, 4)] == [0.5, 1.0, 2.0, 3.0]
    assert policy.should_retry(3, elapsed_s=9.9)
    assert not policy.should_retry(4, elapsed_s=0.0)
    assert not policy.should_retry(1, elapsed_s=10.0)
    assert policy.next_delay(1, elapsed_s=0.0, key="k") == policy.delay_for_attempt(1, key="k")
    assert policy.next_delay(4) is None
    with pytest.raises(ValueError):
        RetryPolicy(max_attempts=0)
    with pytest.raises(ValueError):
        RetryPolicy(base_delay_s=-1)
    with pytest.raises(ValueError):
        RetryPolicy(jitter_ratio=1.5)
    with pytest.raises(ValueError):
        policy.delay_for_attempt(0)


def test_evaluate_retry_respects_attempts_timeout_and_budget():
    policy = RetryPolicy(max_attempts=3, base_delay_s=1.0, max_delay_s=8.0, jitter_ratio=0.0, max_elapsed_s=5.0)
    budget = RetryBudget(1)
    first = evaluate_retry(policy, 1, elapsed_s=0.0, key="x", budget=budget)
    assert first.retry and first.delay_s == 1.0 and first.reason == "retry"
    assert budget.remaining == 0
    assert evaluate_retry(policy, 1, elapsed_s=0.0, key="x", budget=budget).reason == "retry_budget"
    assert evaluate_retry(policy, 3, elapsed_s=0.0).reason == "max_attempts"
    assert evaluate_retry(policy, 1, elapsed_s=5.0).reason == "timeout_budget"
    budget.reset()
    assert budget.remaining == 1


def test_durable_dlq_persists_lists_and_redrives_controlled(tmp_path: Path):
    path = tmp_path / "dlq.sqlite3"
    with DeadLetterQueue(path, max_redrive_attempts=2) as dlq:
        id1 = dlq.dead_letter("poa.t1.demo.op", {"n": 1}, error="boom", attempts=3, message_id="m1", at_s=100.0)
        id2 = dlq.dead_letter("poa.t1.demo.other", {"n": 2}, error="boom", attempts=2, at_s=101.0)
        assert id1 == "m1"
        assert dlq.dead_letter("poa.t1.demo.op", {"n": 1}, error="retry", attempts=4, message_id="m1", at_s=102.0) == "m1"
        assert [m["id"] for m in dlq.list_dead()] == ["m1", id2]
        assert [m["id"] for m in dlq.list_dead(subject_prefix="poa.t1.demo.ot")] == [id2]

    with DeadLetterQueue(path, max_redrive_attempts=2) as dlq:
        assert dlq.get("m1")["attempts"] == 4
        seen = []
        result = dlq.redrive("m1", lambda subject, payload: seen.append((subject, payload)), now_s=110.0)
        assert result == {"status": "redriven", "message_id": "m1", "redrive_attempts": 1}
        assert seen == [("poa.t1.demo.op", {"n": 1})]
        assert dlq.get("m1")["status"] == "redriven"
        assert [m["id"] for m in dlq.list_dead()] == [id2]

        def fail(_subject, _payload):
            raise RuntimeError("still down")

        first = dlq.redrive(id2, fail, now_s=111.0)
        assert first["status"] == "dead" and first["redrive_attempts"] == 1
        second = dlq.redrive(id2, fail, now_s=112.0)
        assert second["status"] == "exhausted" and second["redrive_attempts"] == 2
        assert dlq.redrive(id2, fail, now_s=113.0)["status"] == "exhausted"


def test_dlq_deterministic_id_and_redrive_all_limits(tmp_path: Path):
    with DeadLetterQueue(tmp_path / "d.sqlite3") as dlq:
        first = dlq.dead_letter("s.1", {"a": 1, "b": 2})
        again = dlq.dead_letter("s.1", {"b": 2, "a": 1})
        assert first == again
        dlq.dead_letter("s.2", {"a": 2})
        summary = dlq.redrive_all(lambda _s, _p: None, limit=1, now_s=10.0)
        assert summary["schema"] == "uritime.uribus.dlq-redrive/v1"
        assert summary["attempted"] == 1
        assert summary["counts"] == {"redriven": 1}
        assert len(dlq.list_dead()) == 1
        with pytest.raises(ValueError):
            dlq.list_dead(limit=0)
        with pytest.raises(ValueError):
            dlq.dead_letter("", {})
