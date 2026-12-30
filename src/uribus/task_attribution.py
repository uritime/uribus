# SPDX-License-Identifier: Apache-2.0
"""Read-only G12 task-attribution and receipt-correlation verifier (Atlas r6.83).

Correlates URI Bus records with authoritative producer/receipt records strictly
via explicit identity keys (``receipt_digest``, ``proposal_id``, ``dedupe_key``,
``event_id``, ``command_id``, ``causation_id``). Never infers ticket IDs from
run IDs, PR numbers, short IDs, branches, or summaries. Explicitly distinguishes
invalid, unbound, ambiguous, and attributed records without I/O, mutation, or
authority escalation.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from uribus.reference_contract import (
    _RAW_PATH_RE,
    _SENSITIVE_KEY_RE,
    _SENSITIVE_VAL_RE,
)

TASK_ATTRIBUTION_SCHEMA = "uritime.uribus.task-attribution/v1"
AUTHORITY = "observation_only_no_execution_grant"
ATTRIBUTION_STATUSES: tuple[str, ...] = (
    "ATTRIBUTED_DIRECT",
    "ATTRIBUTED_BY_RECEIPT",
    "UNBOUND",
    "AMBIGUOUS",
)
AUTHORITATIVE_JOIN_KEYS: tuple[str, ...] = (
    "receipt_digest",
    "proposal_id",
    "dedupe_key",
    "event_id",
    "command_id",
    "causation_id",
)

_ALLOWED_RECORD_AUTHORITIES = frozenset(
    {
        "observation_only_no_execution_grant",
        "advisory_only",
        "catalog_only_no_execution_grant",
    }
)
_ALLOWED_AUTH_KEYS = frozenset({"authority", "grants_execution_authority"})
_HARD_FAIL_CODES = frozenset(
    {
        "INVALID_RECORDS_PAYLOAD",
        "INVALID_RECEIPTS_PAYLOAD",
        "INVALID_FILTER_ARGUMENT",
        "RECORD_NOT_MAPPING",
        "INVALID_RECEIPT",
        "HYGIENE_VIOLATION",
        "AUTHORITY_ESCALATION_FORBIDDEN",
        "MISSING_RECORD_IDENTITY",
        "INVALID_TICKET_FORMAT",
        "INVALID_RECEIPT_DIGEST",
    }
)

_CANONICAL_TICKET_RE = re.compile(
    r"^(?:[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*[:#])?"
    r"(?:ticket-[0-9]{3,}|(?!(?:PR|RUN)-)[A-Z]{2,10}-[0-9]{2,})$"
)
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_TOKEN_RE = re.compile(
    r"(?:"
    + "gh"
    + r"p_[A-Za-z0-9]{20,}|"
    + "github_"
    + r"pat_[A-Za-z0-9_]{20,}|"
    + "sk"
    + r"-[A-Za-z0-9_-]{16,}|"
    + "AK"
    + r"IA[0-9A-Z]{16}|"
    + "PRIV"
    + r"ATE KEY)",
    re.IGNORECASE,
)

_SCOPE_PATHS: tuple[str, ...] = (
    "scope",
    "scope_uri",
    "metadata.scope_uri",
    "canonical.scope_uri",
)
_DIRECT_TICKET_PATHS: tuple[str, ...] = (
    "ticket_id",
    "ticket",
    "metadata.ticket_id",
    "metadata.ticket",
    "metadata.ticket_ref",
    "canonical.ticket_id",
)
_RECEIPT_TICKET_PATHS: tuple[str, ...] = (
    "ticket_id",
    "assigned_ticket_id",
    "ticket",
)
_RECORD_JOIN_PATHS: dict[str, tuple[str, ...]] = {
    "receipt_digest": (
        "receipt_digest",
        "metadata.receipt_digest",
        "receipt.digest",
        "receipt.receipt_digest",
    ),
    "proposal_id": (
        "proposal_id",
        "metadata.proposal_id",
        "receipt.proposal_id",
        "receipt.proposal",
    ),
    "dedupe_key": (
        "dedupe_key",
        "metadata.dedupe_key",
        "receipt.dedupe_key",
        "receipt.dedupe",
    ),
    "event_id": ("event_id",),
    "command_id": ("command_id",),
    "causation_id": ("causation_id",),
}
_RECEIPT_JOIN_PATHS: dict[str, tuple[str, ...]] = {
    "receipt_digest": ("receipt_digest", "digest"),
    "proposal_id": ("proposal_id", "proposal"),
    "dedupe_key": ("dedupe_key", "dedupe"),
    "event_id": ("event_id",),
    "command_id": ("command_id",),
    "causation_id": ("causation_id",),
}


def _is_bounded_text(value: Any, *, max_len: int = 256) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value) <= max_len
        and not any(ord(ch) < 32 for ch in value)
    )


def _deep_get(mapping: Mapping[str, Any], path: str) -> Any:
    current: Any = mapping
    for part in path.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _has_hygiene_violation(value: Any, *, allow_auth_keys: bool = False) -> bool:
    """Recursively reject binary values, sensitive keys, host paths, and tokens."""
    if isinstance(value, (bytes, bytearray)):
        return True
    if isinstance(value, str):
        return bool(
            _RAW_PATH_RE.search(value)
            or _SENSITIVE_VAL_RE.search(value)
            or _TOKEN_RE.search(value)
        )
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                return True
            if not (allow_auth_keys and key in _ALLOWED_AUTH_KEYS) and _SENSITIVE_KEY_RE.search(key):
                return True
            if _has_hygiene_violation(item):
                return True
        return False
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return any(_has_hygiene_violation(item) for item in value)
    return False


def _has_authority_escalation(raw: Mapping[str, Any]) -> bool:
    return (
        raw.get("grants_execution_authority") is True
        or raw.get("execution_allowed") is True
        or raw.get("acceptance_granted") is True
        or ("authority" in raw and raw["authority"] not in _ALLOWED_RECORD_AUTHORITIES)
    )


def _parse_allowed_scopes(
    allowed_scopes: Iterable[str] | None,
    findings: set[str],
) -> set[str] | None:
    if allowed_scopes is None:
        return None
    if isinstance(allowed_scopes, (str, bytes, Mapping)) or not isinstance(
        allowed_scopes, Iterable
    ):
        findings.add("INVALID_FILTER_ARGUMENT")
        return None
    collected: set[str] = set()
    for item in allowed_scopes:
        if not _is_bounded_text(item):
            findings.add("INVALID_FILTER_ARGUMENT")
            return None
        collected.add(item.strip())
    return collected


def _extract_scope(raw: Mapping[str, Any]) -> tuple[str | None, bool]:
    """Return (scope, valid). Missing scope yields (None, True)."""
    for path in _SCOPE_PATHS:
        value = _deep_get(raw, path)
        if value is None or value == "":
            continue
        if not _is_bounded_text(value):
            return None, False
        return value.strip(), True
    return None, True


def _extract_optional_text(raw: Mapping[str, Any], paths: tuple[str, ...]) -> tuple[str | None, bool]:
    for path in paths:
        value = _deep_get(raw, path)
        if value is None or value == "":
            continue
        if not _is_bounded_text(value):
            return None, False
        return value.strip(), True
    return None, True


def _extract_ticket_candidates(
    raw: Mapping[str, Any],
    paths: tuple[str, ...],
) -> tuple[list[str], bool]:
    """Return (unique_sorted_canonical_tickets, valid)."""
    found: set[str] = set()
    for path in paths:
        value = _deep_get(raw, path)
        if value is None or value == "":
            continue
        if not isinstance(value, str):
            return [], False
        text = value.strip()
        if not text or _CANONICAL_TICKET_RE.fullmatch(text) is None:
            return [], False
        found.add(text)
    return sorted(found), True


def _extract_join_keys(
    raw: Mapping[str, Any],
    path_map: Mapping[str, tuple[str, ...]],
    findings: set[str],
) -> tuple[dict[str, str], bool]:
    """Extract authoritative join keys; validate digest format fail-closed."""
    keys: dict[str, str] = {}
    for key_name in AUTHORITATIVE_JOIN_KEYS:
        for path in path_map[key_name]:
            value = _deep_get(raw, path)
            if value is None or value == "":
                continue
            if not _is_bounded_text(value):
                if key_name == "receipt_digest":
                    findings.add("INVALID_RECEIPT_DIGEST")
                return {}, False
            text = value.strip()
            if key_name == "receipt_digest" and _DIGEST_RE.fullmatch(text) is None:
                findings.add("INVALID_RECEIPT_DIGEST")
                return {}, False
            keys[key_name] = text
            break
    return keys, True


def _index_receipts(
    receipts: Sequence[Mapping[str, Any]] | None,
    scope_set: set[str] | None,
    findings: set[str],
) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], int, int]:
    """Validate and index in-scope authoritative receipts."""
    index: dict[str, dict[str, list[dict[str, Any]]]] = {k: {} for k in AUTHORITATIVE_JOIN_KEYS}
    if receipts is None:
        return index, 0, 0
    if isinstance(receipts, (str, bytes, Mapping)) or not isinstance(receipts, Sequence):
        findings.add("INVALID_RECEIPTS_PAYLOAD")
        return index, 0, 0

    receipt_count = 0
    invalid_receipt_count = 0
    for idx, raw in enumerate(receipts):
        if not isinstance(raw, Mapping):
            findings.add("INVALID_RECEIPT")
            invalid_receipt_count += 1
            continue
        if _has_authority_escalation(raw):
            findings.add("AUTHORITY_ESCALATION_FORBIDDEN")
            invalid_receipt_count += 1
            continue
        if _has_hygiene_violation(raw, allow_auth_keys=True):
            findings.add("HYGIENE_VIOLATION")
            invalid_receipt_count += 1
            continue

        scope, scope_ok = _extract_scope(raw)
        if not scope_ok:
            findings.add("INVALID_RECEIPT")
            invalid_receipt_count += 1
            continue
        if scope_set is not None and (scope is None or scope not in scope_set):
            continue

        tickets, tickets_ok = _extract_ticket_candidates(raw, _RECEIPT_TICKET_PATHS)
        if not tickets_ok:
            findings.add("INVALID_TICKET_FORMAT")
            invalid_receipt_count += 1
            continue
        if len(tickets) != 1:
            findings.add("INVALID_RECEIPT")
            invalid_receipt_count += 1
            continue

        join_keys, keys_ok = _extract_join_keys(raw, _RECEIPT_JOIN_PATHS, findings)
        if not keys_ok or not join_keys:
            if keys_ok:
                findings.add("INVALID_RECEIPT")
            invalid_receipt_count += 1
            continue

        receipt_entry = {
            "receipt_idx": idx,
            "ticket_id": tickets[0],
            "scope": scope,
        }
        for key_name, key_val in join_keys.items():
            index[key_name].setdefault(key_val, []).append(receipt_entry)
        receipt_count += 1

    return index, receipt_count, invalid_receipt_count


def _canonical_digest(body: Mapping[str, Any]) -> str:
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def correlate_task_attribution(
    records: Sequence[Mapping[str, Any]],
    receipts: Sequence[Mapping[str, Any]] | None = None,
    *,
    allowed_scopes: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Correlate records to canonical tickets using only authoritative producer/receipt links."""
    findings: set[str] = set()
    scope_set = _parse_allowed_scopes(allowed_scopes, findings)
    receipt_index, receipt_count, invalid_receipt_count = _index_receipts(
        receipts, scope_set, findings
    )

    counts_by_status: dict[str, int] = {
        "attributed_direct": 0,
        "attributed_by_receipt": 0,
        "unbound": 0,
        "ambiguous": 0,
        "invalid": 0,
    }
    excluded_scope_count = 0
    entries: list[dict[str, Any]] = []

    if isinstance(records, (str, bytes, Mapping)) or not isinstance(records, Sequence):
        findings.add("INVALID_RECORDS_PAYLOAD")
    else:
        for raw in records:
            if not isinstance(raw, Mapping):
                findings.add("RECORD_NOT_MAPPING")
                counts_by_status["invalid"] += 1
                continue
            if _has_authority_escalation(raw):
                findings.add("AUTHORITY_ESCALATION_FORBIDDEN")
                counts_by_status["invalid"] += 1
                continue
            if _has_hygiene_violation(raw, allow_auth_keys=True):
                findings.add("HYGIENE_VIOLATION")
                counts_by_status["invalid"] += 1
                continue

            scope, scope_ok = _extract_scope(raw)
            if not scope_ok:
                findings.add("MISSING_RECORD_IDENTITY")
                counts_by_status["invalid"] += 1
                continue
            if scope_set is not None and (scope is None or scope not in scope_set):
                excluded_scope_count += 1
                continue

            event_id, event_ok = _extract_optional_text(raw, ("event_id",))
            command_id, command_ok = _extract_optional_text(raw, ("command_id",))
            parent_id, parent_ok = _extract_optional_text(
                raw, ("parent_event_id", "parent_id", "parent_run_id")
            )
            causation_id, causation_ok = _extract_optional_text(raw, ("causation_id",))
            if not (event_ok and command_ok and parent_ok and causation_ok):
                findings.add("MISSING_RECORD_IDENTITY")
                counts_by_status["invalid"] += 1
                continue
            record_id = event_id or command_id
            if record_id is None:
                findings.add("MISSING_RECORD_IDENTITY")
                counts_by_status["invalid"] += 1
                continue

            direct_tickets, tickets_ok = _extract_ticket_candidates(raw, _DIRECT_TICKET_PATHS)
            if not tickets_ok:
                findings.add("INVALID_TICKET_FORMAT")
                counts_by_status["invalid"] += 1
                continue

            join_keys, keys_ok = _extract_join_keys(raw, _RECORD_JOIN_PATHS, findings)
            if not keys_ok:
                if "INVALID_RECEIPT_DIGEST" not in findings:
                    findings.add("MISSING_RECORD_IDENTITY")
                counts_by_status["invalid"] += 1
                continue

            matched_by_idx: dict[int, dict[str, Any]] = {}
            matched_join_keys: set[str] = set()
            for key_name, key_val in join_keys.items():
                hits = receipt_index[key_name].get(key_val)
                if hits:
                    matched_join_keys.add(key_name)
                    for hit in hits:
                        matched_by_idx[hit["receipt_idx"]] = hit

            matched_receipts = list(matched_by_idx.values())
            receipt_tickets = sorted({hit["ticket_id"] for hit in matched_receipts})
            scope_mismatch = any(
                scope is not None and hit["scope"] is not None and hit["scope"] != scope
                for hit in matched_receipts
            )
            direct_conflict = len(direct_tickets) > 1
            receipt_conflict = len(receipt_tickets) > 1
            cross_conflict = (
                len(direct_tickets) == 1
                and len(receipt_tickets) == 1
                and direct_tickets[0] != receipt_tickets[0]
            )

            if scope_mismatch:
                findings.add("SCOPE_MISMATCH_RECEIPT")
            if direct_conflict or receipt_conflict or cross_conflict:
                findings.add("CONFLICTING_TICKET_ATTRIBUTION")

            if scope_mismatch or direct_conflict or receipt_conflict or cross_conflict:
                attribution_status = "AMBIGUOUS"
                attribution_source = "conflict"
                ticket_id: str | None = None
                counts_by_status["ambiguous"] += 1
            elif len(direct_tickets) == 1:
                attribution_status = "ATTRIBUTED_DIRECT"
                attribution_source = "direct_and_receipt" if matched_receipts else "direct"
                ticket_id = direct_tickets[0]
                counts_by_status["attributed_direct"] += 1
            elif len(receipt_tickets) == 1:
                attribution_status = "ATTRIBUTED_BY_RECEIPT"
                attribution_source = "receipt"
                ticket_id = receipt_tickets[0]
                counts_by_status["attributed_by_receipt"] += 1
            else:
                attribution_status = "UNBOUND"
                attribution_source = "none"
                ticket_id = None
                counts_by_status["unbound"] += 1
                findings.add("UNBOUND_RECORD")

            entries.append(
                {
                    "record_id": record_id,
                    "event_id": event_id,
                    "command_id": command_id,
                    "parent_id": parent_id,
                    "causation_id": causation_id,
                    "scope": scope,
                    "attribution_status": attribution_status,
                    "attribution_source": attribution_source,
                    "ticket_id": ticket_id,
                    "matched_join_keys": sorted(matched_join_keys),
                    "matched_receipt_count": len(matched_receipts),
                }
            )

    entries.sort(
        key=lambda item: (
            item["record_id"],
            item["scope"] or "",
            item["attribution_status"],
            item["ticket_id"] or "",
        )
    )

    record_count = sum(counts_by_status.values())
    attributed_count = (
        counts_by_status["attributed_direct"] + counts_by_status["attributed_by_receipt"]
    )
    attribution_ratio: float | None = (
        round(attributed_count / record_count, 6) if record_count > 0 else None
    )
    first_unattributed_record_id = next(
        (
            item["record_id"]
            for item in entries
            if item["attribution_status"] in {"UNBOUND", "AMBIGUOUS"}
        ),
        None,
    )

    sorted_findings = sorted(findings)
    if any(code in _HARD_FAIL_CODES for code in sorted_findings):
        status = "FAIL"
        valid = False
    elif record_count == 0 or counts_by_status["ambiguous"] > 0:
        status = "HOLD"
        valid = False
    elif counts_by_status["unbound"] > 0:
        status = "HOLD"
        valid = True
    else:
        status = "READY"
        valid = True

    body: dict[str, Any] = {
        "schema": TASK_ATTRIBUTION_SCHEMA,
        "authority": AUTHORITY,
        "grants_execution_authority": False,
        "execution_allowed": False,
        "auto_import": False,
        "acceptance_granted": False,
        "production_gate": "HOLD",
        "heuristic_inference_used": False,
        "valid": valid,
        "status": status,
        "record_count": record_count,
        "excluded_scope_count": excluded_scope_count,
        "receipt_count": receipt_count,
        "invalid_receipt_count": invalid_receipt_count,
        "attributed_count": attributed_count,
        "attribution_ratio": attribution_ratio,
        "counts_by_status": counts_by_status,
        "first_unattributed_record_id": first_unattributed_record_id,
        "findings": sorted_findings,
        "entries": entries,
    }
    return {**body, "view_digest": _canonical_digest(body)}
