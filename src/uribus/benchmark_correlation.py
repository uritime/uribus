"""Correlated PLAN -> proposal -> test -> final lifecycle for benchmark runs on URIBus (UB-01)."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from urtlog import UriBus
from urtlog.uribus import UriBusConflictError

SCHEMA = "uritime.uribus.correlated-benchmark/v1"
PLAN_URI = "proc://bench/plan/record"
PROPOSAL_URI = "proc://bench/proposal/record"
TEST_URI = "proc://bench/test/execute"
FINAL_URI = "proc://bench/final/commit"


def _require_nonempty(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value.strip()


def _require_urn(value: Any, label: str) -> str:
    text = _require_nonempty(value, label)
    if not text.startswith("urn:") or len(text) < 6 or any(ch.isspace() for ch in text):
        raise ValueError(f"{label} must be a valid URN")
    return text


def _canonical_sha256(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def register_correlated_benchmark_handlers(
    bus: UriBus,
    test_handler: Callable[[dict[str, Any], Any], dict[str, Any]],
    *,
    allowed_roles: tuple[str, ...] = ("bench",),
) -> None:
    """Register minimal deterministic benchmark stage handlers on a UriBus instance."""
    bus.register_handler(
        PLAN_URI,
        lambda args, _env: {"stage": "plan", **args},
        allowed_roles=allowed_roles,
    )
    bus.register_handler(
        PROPOSAL_URI,
        lambda args, _env: {"stage": "proposal", **args},
        allowed_roles=allowed_roles,
    )
    bus.register_handler(
        TEST_URI,
        lambda args, env: {"stage": "test", **args, "outcome": test_handler(args, env)},
        allowed_roles=allowed_roles,
    )
    bus.register_handler(
        FINAL_URI,
        lambda args, _env: {"stage": "final", **args},
        allowed_roles=allowed_roles,
    )


def run_correlated_attempt(
    bus: UriBus,
    *,
    run_id: str,
    case_id: str,
    attempt: int,
    input_urn: str,
    actor: str = "bench",
    roles: tuple[str, ...] = ("bench",),
    mark_final: bool = False,
) -> dict[str, Any]:
    """Execute one correlated benchmark attempt without duplicating the final result on retry."""
    clean_run = _require_nonempty(run_id, "run_id")
    clean_case = _require_nonempty(case_id, "case_id")
    clean_input = _require_urn(input_urn, "input_urn")
    if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
        raise ValueError("attempt must be an integer >= 1")

    corr_id = f"{clean_run}:{clean_case}:attempt-{attempt}"
    common = {
        "run_id": clean_run,
        "case_id": clean_case,
        "attempt": attempt,
        "correlation_id": corr_id,
        "input_urn": clean_input,
    }
    plan_receipt = bus.call(
        PLAN_URI,
        common,
        actor=actor,
        roles=roles,
        idempotency_key=f"{corr_id}:plan",
    )
    proposal_receipt = bus.call(
        PROPOSAL_URI,
        common,
        actor=actor,
        roles=roles,
        idempotency_key=f"{corr_id}:proposal",
    )
    test_receipt = bus.call(
        TEST_URI,
        common,
        actor=actor,
        roles=roles,
        idempotency_key=f"{corr_id}:test",
    )
    outcome_digest = _canonical_sha256(
        {"correlation_id": corr_id, "result": test_receipt.get("result")}
    )
    output_urn = f"urn:uribus:bench-output:{outcome_digest[:16]}"

    stages: dict[str, Any] = {
        "plan": plan_receipt,
        "proposal": proposal_receipt,
        "test": test_receipt,
    }
    final_deduplicated = False
    if mark_final:
        try:
            final_receipt = bus.call(
                FINAL_URI,
                {
                    "run_id": clean_run,
                    "case_id": clean_case,
                    "winning_attempt": attempt,
                    "input_urn": clean_input,
                    "output_urn": output_urn,
                },
                actor=actor,
                roles=roles,
                idempotency_key=f"{clean_run}:{clean_case}:final",
            )
            stages["final"] = final_receipt
            final_deduplicated = bool(final_receipt.get("replayed"))
        except UriBusConflictError as exc:
            stages["final"] = {
                "status": "already_finalized",
                "code": exc.code,
                "replayed": False,
                "duplicate_blocked": True,
            }
            final_deduplicated = True

    return {
        "schema": SCHEMA,
        "run_id": clean_run,
        "case_id": clean_case,
        "attempt": attempt,
        "correlation_id": corr_id,
        "input_urn": clean_input,
        "output_urn": output_urn,
        "stages": stages,
        "final_deduplicated": final_deduplicated,
    }
