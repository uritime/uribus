"""Tests for PLAN/LOG reference contract, retention separation, and actor auth (UB-02)."""
from __future__ import annotations

import copy

import pytest

from uribus.reference_contract import SCHEMA, authorize_reference_access, validate_reference


def _ref(kind: str = "PLAN", retention: str = "plan_ephemeral") -> dict:
    return {
        "schema": SCHEMA,
        "kind": kind,
        "ref_id": f"ref-{kind.lower()}-001",
        "scope": "tenant:acme/proj:demo",
        "owner_actor": "agent:owner",
        "revision": "a" * 40,
        "digest": "sha256:" + "b" * 64,
        "idempotency_key": f"idem-{kind.lower()}-001",
        "vault_tier": "restricted",
        "retention_class": retention,
        "arguments": {"mode": "dry_run"},
    }


def test_valid_plan_and_log_keep_separate_retention_and_authorize_owner_or_grant() -> None:
    plan = _ref("PLAN", "plan_ephemeral")
    log = _ref("LOG", "audit_immutable")
    before = copy.deepcopy(plan)
    assert validate_reference(plan) == before
    assert validate_reference(log)["retention_class"] == "audit_immutable"
    assert authorize_reference_access(plan, actor="agent:owner", actor_scope=plan["scope"])["access_reason"] == "owner"
    assert (
        authorize_reference_access(
            log,
            actor="agent:auditor",
            actor_scope="tenant:audit",
            grants={("agent:auditor", log["ref_id"])},
        )["access_reason"]
        == "explicit_grant"
    )
    with pytest.raises(PermissionError):
        authorize_reference_access(log, actor="agent:foreign", actor_scope="tenant:other")


@pytest.mark.parametrize(
    "mut",
    [
        {"revision": "main"},
        {"digest": "md5:1234"},
        {"vault_tier": "public"},
        {"retention_class": "audit_immutable"},
        {"arguments": {"blob": b"\x00\x01"}},
        {"arguments": {"file_path": "/etc/passwd"}},
        {"arguments": {"note": "../secret.txt"}},
        {"arguments": {"token": "xyz"}},
        {"arguments": {"header": "Bearer abc.def"}},
    ],
)
def test_rejects_mutable_revision_binaries_paths_secrets_and_wrong_retention(mut: dict) -> None:
    bad = _ref("PLAN", "plan_ephemeral")
    bad.update(mut)
    with pytest.raises(ValueError):
        validate_reference(bad)
