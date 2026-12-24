"""PLAN/LOG reference contract enforcing scope, immutability, retention, and zero secrets (UB-02)."""
from __future__ import annotations

import copy
import re
from typing import Any

SCHEMA = "uritime.uribus.reference-contract/v1"
_ALLOWED_KINDS = frozenset({"PLAN", "LOG"})
_ALLOWED_RETENTION = frozenset({"plan_ephemeral", "audit_immutable", "restricted_vault"})
_REVISION_RE = re.compile(r"^(?:[a-f0-9]{40}|sha256:[a-f0-9]{64})$")
_DIGEST_RE = re.compile(r"^sha256:[a-f0-9]{64}$")
_RAW_PATH_RE = re.compile(r"(?:^/|^[A-Za-z]:\\|\.\./|\\\.\.)")
_SENSITIVE_KEY_RE = re.compile(r"(?:secret|token|password|binary|payload_bytes|raw_path|audio|file_path|cookie|auth)", re.IGNORECASE)
_SENSITIVE_VAL_RE = re.compile(r"(?:bearer\s+\S+|[?&](?:token|key|sig|password)=|data:[^;]+;base64,)", re.IGNORECASE)


def validate_reference(ref: dict[str, Any]) -> dict[str, Any]:
    """Validate a PLAN/LOG reference without permitting binaries, host paths, or sensitive arguments."""
    if not isinstance(ref, dict):
        raise ValueError("reference must be a dict")
    if ref.get("schema") != SCHEMA:
        raise ValueError(f"schema must equal {SCHEMA!r}")
    kind = ref.get("kind")
    if kind not in _ALLOWED_KINDS:
        raise ValueError(f"kind must be one of {sorted(_ALLOWED_KINDS)}")
    for field in ("ref_id", "scope", "idempotency_key", "owner_actor"):
        val = ref.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"{field} must be a non-empty string")
        if _RAW_PATH_RE.search(val) or _SENSITIVE_VAL_RE.search(val):
            raise ValueError(f"{field} contains forbidden path or credential pattern")
    revision = ref.get("revision")
    if not isinstance(revision, str) or _REVISION_RE.fullmatch(revision) is None:
        raise ValueError("revision must be immutable (40-char commit SHA or sha256:<64 hex>)")
    digest = ref.get("digest")
    if not isinstance(digest, str) or _DIGEST_RE.fullmatch(digest) is None:
        raise ValueError("digest must be sha256:<64 hex>")
    vault_tier = ref.get("vault_tier", "restricted")
    if vault_tier != "restricted":
        raise ValueError("PLAN/LOG references require vault_tier='restricted'")
    retention_class = ref.get("retention_class")
    expected_classes = {"PLAN": {"plan_ephemeral", "restricted_vault"}, "LOG": {"audit_immutable", "restricted_vault"}}[kind]
    if retention_class not in _ALLOWED_RETENTION or retention_class not in expected_classes:
        raise ValueError(f"retention_class {retention_class!r} is not valid for {kind} (retention must stay separated)")
    args = ref.get("arguments", {})
    if not isinstance(args, dict):
        raise ValueError("arguments must be a dict")
    for k, v in args.items():
        if not isinstance(k, str) or _SENSITIVE_KEY_RE.search(k):
            raise ValueError(f"forbidden sensitive/binary/path argument key: {k!r}")
        if isinstance(v, (bytes, bytearray)):
            raise ValueError("binary arguments are forbidden in references")
        if isinstance(v, str) and (_RAW_PATH_RE.search(v) or _SENSITIVE_VAL_RE.search(v)):
            raise ValueError(f"argument {k!r} contains forbidden path or sensitive value")
    return copy.deepcopy(ref)


def authorize_reference_access(
    ref: dict[str, Any],
    *,
    actor: str,
    actor_scope: str,
    grants: set[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Fail closed when a foreign actor attempts to read a restricted reference without explicit grant."""
    validated = validate_reference(ref)
    if not actor or not actor_scope:
        raise PermissionError("actor and actor_scope are required")
    same_owner = actor == validated["owner_actor"] and actor_scope == validated["scope"]
    explicit_grant = bool(grants and (actor, validated["ref_id"]) in grants)
    if not same_owner and not explicit_grant:
        raise PermissionError(f"foreign actor {actor!r} in scope {actor_scope!r} is not authorized for {validated['ref_id']}")
    return {
        "ref_id": validated["ref_id"],
        "kind": validated["kind"],
        "scope": validated["scope"],
        "revision": validated["revision"],
        "digest": validated["digest"],
        "vault_tier": validated["vault_tier"],
        "retention_class": validated["retention_class"],
        "authorized": True,
        "access_reason": "owner" if same_owner else "explicit_grant",
    }
