# SPDX-License-Identifier: Apache-2.0
"""Read-only evidence metadata interoperability view for URI Bus (Atlas r6.79).

Normalizes metadata-only evidence records without file/network I/O, mutation, or
authority escalation. Explicitly separates declared, source_tested, native_tested,
unknown_or_not_run, and independent_acceptance while enforcing scope isolation,
freshness bounds, ambiguous-mapping detection, and hygiene checks.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from uribus.reference_contract import (
    _RAW_PATH_RE,
    _SENSITIVE_KEY_RE,
    _SENSITIVE_VAL_RE,
)

EVIDENCE_VIEW_SCHEMA = "uritime.uribus.evidence-metadata-view/v1"
AUTHORITY = "observation_only_no_execution_grant"
QUALIFICATION_STATES: tuple[str, ...] = (
    "declared",
    "source_tested",
    "native_tested",
    "unknown_or_not_run",
    "independent_acceptance",
)
FRESHNESS_STATES: tuple[str, ...] = ("fresh", "stale", "unknown")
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
        "INVALID_FILTER_ARGUMENT",
        "RECORD_NOT_MAPPING",
        "HYGIENE_VIOLATION",
        "AUTHORITY_ESCALATION_FORBIDDEN",
        "MISSING_SCOPE",
        "MISSING_SOURCE_IDENTITY",
        "MISSING_SCHEMA_VERSION",
        "INVALID_URI_NAMESPACE",
        "INVALID_REVISION",
        "INVALID_EVIDENCE_DIGEST",
        "INVALID_QUALIFICATION_STATE",
        "UNVERIFIED_ACCEPTANCE_CLAIM",
        "UNPINNED_TEST_CLAIM",
    }
)
_REVISION_RE = re.compile(r"^(?:[0-9a-f]{40}|sha256:[0-9a-f]{64})$")
_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_URI_NS_RE = re.compile(
    r"^(?:[a-z][a-z0-9+.-]*://[^\s]+|urn:[a-z0-9][a-z0-9-]{0,31}:[^\s]+)$"
)
_RFC3339_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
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


def _is_bounded_text(value: Any, *, max_len: int = 256) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and len(value) <= max_len
        and not any(ord(ch) < 32 for ch in value)
    )


def _parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or _RFC3339_UTC_RE.fullmatch(value) is None:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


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


def _parse_filters(
    allowed_scopes: Iterable[str] | None,
    as_of: str | None,
    max_age_hours: float | None,
    findings: set[str],
) -> tuple[set[str] | None, datetime | None, float | None]:
    scope_set: set[str] | None = None
    if allowed_scopes is not None:
        if isinstance(allowed_scopes, (str, bytes, Mapping)) or not isinstance(
            allowed_scopes, Iterable
        ):
            findings.add("INVALID_FILTER_ARGUMENT")
        else:
            collected: set[str] = set()
            for item in allowed_scopes:
                if not _is_bounded_text(item):
                    findings.add("INVALID_FILTER_ARGUMENT")
                    collected = set()
                    break
                collected.add(item.strip())
            if "INVALID_FILTER_ARGUMENT" not in findings:
                scope_set = collected

    as_of_dt: datetime | None = None
    if as_of is not None:
        as_of_dt = _parse_utc(as_of)
        if as_of_dt is None:
            findings.add("INVALID_FILTER_ARGUMENT")

    age_limit: float | None = None
    if max_age_hours is not None:
        if (
            isinstance(max_age_hours, bool)
            or not isinstance(max_age_hours, (int, float))
            or not math.isfinite(max_age_hours)
            or max_age_hours <= 0
        ):
            findings.add("INVALID_FILTER_ARGUMENT")
        else:
            age_limit = float(max_age_hours)

    return scope_set, as_of_dt, age_limit


def _evaluate_freshness(
    raw: Mapping[str, Any],
    as_of_dt: datetime | None,
    age_limit: float | None,
    findings: set[str],
) -> str:
    if as_of_dt is None or age_limit is None:
        return "unknown"
    observed_dt = _parse_utc(raw.get("observed_at"))
    if observed_dt is None or observed_dt > as_of_dt:
        findings.add("FRESHNESS_UNKNOWN")
        return "unknown"
    if (as_of_dt - observed_dt).total_seconds() > age_limit * 3600.0:
        findings.add("STALE_EVIDENCE")
        return "stale"
    return "fresh"


def _normalize_missing_caps(raw: Mapping[str, Any], findings: set[str]) -> list[str]:
    caps_raw = raw.get("missing_capabilities")
    if caps_raw is None:
        return []
    if isinstance(caps_raw, (str, bytes)) or not isinstance(caps_raw, Sequence):
        findings.add("INVALID_FILTER_ARGUMENT")
        return []
    caps: set[str] = set()
    for item in caps_raw:
        if not _is_bounded_text(item, max_len=128):
            findings.add("INVALID_FILTER_ARGUMENT")
            return []
        caps.add(item.strip())
    return sorted(caps)


def _normalize_record(
    raw: Any,
    scope_set: set[str] | None,
    as_of_dt: datetime | None,
    age_limit: float | None,
    findings: set[str],
) -> tuple[dict[str, Any] | None, bool]:
    """Validate and normalize one record; return (entry, excluded_by_scope)."""
    if not isinstance(raw, Mapping):
        findings.add("RECORD_NOT_MAPPING")
        return None, False
    if (
        raw.get("grants_execution_authority") is True
        or raw.get("execution_allowed") is True
        or raw.get("acceptance_granted") is True
        or ("authority" in raw and raw["authority"] not in _ALLOWED_RECORD_AUTHORITIES)
    ):
        findings.add("AUTHORITY_ESCALATION_FORBIDDEN")
        return None, False
    if _has_hygiene_violation(raw, allow_auth_keys=True):
        findings.add("HYGIENE_VIOLATION")
        return None, False

    scope_val = raw.get("scope")
    if not _is_bounded_text(scope_val):
        findings.add("MISSING_SCOPE")
        return None, False
    scope = scope_val.strip()
    if scope_set is not None and scope not in scope_set:
        return None, True

    source_identity = raw.get("source_identity")
    schema_version = raw.get("schema_version")
    uri_namespace = raw.get("uri_namespace")
    if not _is_bounded_text(source_identity):
        findings.add("MISSING_SOURCE_IDENTITY")
        return None, False
    if not _is_bounded_text(schema_version):
        findings.add("MISSING_SCHEMA_VERSION")
        return None, False
    if not isinstance(uri_namespace, str) or _URI_NS_RE.fullmatch(uri_namespace.strip()) is None:
        findings.add("INVALID_URI_NAMESPACE")
        return None, False

    observed_revision = raw.get("observed_revision")
    if observed_revision is None:
        findings.add("MISSING_REVISION")
        revision_out: str | None = None
    elif isinstance(observed_revision, str) and _REVISION_RE.fullmatch(observed_revision.strip()):
        revision_out = observed_revision.strip()
    else:
        findings.add("INVALID_REVISION")
        return None, False

    evidence_digest = raw.get("evidence_digest")
    if evidence_digest is None:
        digest_out: str | None = None
    elif isinstance(evidence_digest, str) and _DIGEST_RE.fullmatch(evidence_digest.strip()):
        digest_out = evidence_digest.strip()
    else:
        findings.add("INVALID_EVIDENCE_DIGEST")
        return None, False

    state_raw = raw.get("qualification_state")
    if not isinstance(state_raw, str) or state_raw not in QUALIFICATION_STATES:
        findings.add("INVALID_QUALIFICATION_STATE")
        state_out = "unknown_or_not_run"
    else:
        state_out = state_raw

    if state_out == "independent_acceptance":
        producer = raw.get("producer")
        verifier = raw.get("independent_verifier")
        valid_pair = (
            _is_bounded_text(producer)
            and _is_bounded_text(verifier)
            and producer.strip() != verifier.strip()
        )
        if not valid_pair or revision_out is None or digest_out is None:
            findings.add("UNVERIFIED_ACCEPTANCE_CLAIM")
            state_out = "unknown_or_not_run"
    elif state_out in {"source_tested", "native_tested"} and revision_out is None:
        findings.add("UNPINNED_TEST_CLAIM")
        state_out = "unknown_or_not_run"

    freshness = _evaluate_freshness(raw, as_of_dt, age_limit, findings)
    caps = _normalize_missing_caps(raw, findings)
    return (
        {
            "source_identity": source_identity.strip(),
            "schema_version": schema_version.strip(),
            "uri_namespace": uri_namespace.strip(),
            "observed_revision": revision_out,
            "scope": scope,
            "qualification_state": state_out,
            "freshness": freshness,
            "missing_capabilities": caps,
            "evidence_digest": digest_out,
        },
        False,
    )


def _canonical_digest(body: Mapping[str, Any]) -> str:
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def build_evidence_metadata_view(
    records: Sequence[Mapping[str, Any]],
    *,
    allowed_scopes: Iterable[str] | None = None,
    as_of: str | None = None,
    max_age_hours: float | None = None,
) -> dict[str, Any]:
    """Build a deterministic, read-only, non-authoritative evidence metadata view."""
    findings: set[str] = set()
    scope_set, as_of_dt, age_limit = _parse_filters(allowed_scopes, as_of, max_age_hours, findings)
    entries: list[dict[str, Any]] = []
    excluded_scope_count = 0

    if isinstance(records, (str, bytes)) or not isinstance(records, Sequence):
        findings.add("INVALID_RECORDS_PAYLOAD")
    else:
        for raw in records:
            entry, excluded = _normalize_record(raw, scope_set, as_of_dt, age_limit, findings)
            if excluded:
                excluded_scope_count += 1
            elif entry is not None:
                entries.append(entry)

    entries.sort(
        key=lambda item: (
            item["source_identity"],
            item["uri_namespace"],
            item["scope"],
            item["schema_version"],
            item["observed_revision"] or "",
        )
    )

    by_key: dict[tuple[str, str], set[tuple[str | None, str]]] = {}
    all_missing_caps: set[str] = set()
    for item in entries:
        key = (item["source_identity"], item["uri_namespace"])
        by_key.setdefault(key, set()).add((item["observed_revision"], item["schema_version"]))
        all_missing_caps.update(item["missing_capabilities"])

    ambiguous_mappings = sorted(
        f"{src}::{ns}" for (src, ns), variants in by_key.items() if len(variants) > 1
    )
    if ambiguous_mappings:
        findings.add("AMBIGUOUS_MAPPING")

    counts_by_state = {state: 0 for state in QUALIFICATION_STATES}
    counts_by_freshness = {state: 0 for state in FRESHNESS_STATES}
    for item in entries:
        counts_by_state[item["qualification_state"]] += 1
        counts_by_freshness[item["freshness"]] += 1

    sorted_findings = sorted(findings)
    if any(code in _HARD_FAIL_CODES for code in sorted_findings):
        status = "FAIL"
        valid = False
    elif (
        not entries
        or sorted_findings
        or counts_by_state["unknown_or_not_run"] > 0
        or counts_by_freshness["stale"] > 0
        or ambiguous_mappings
        or all_missing_caps
    ):
        status = "HOLD"
        valid = not sorted_findings and bool(entries)
    else:
        status = "READY"
        valid = True

    body: dict[str, Any] = {
        "schema": EVIDENCE_VIEW_SCHEMA,
        "authority": AUTHORITY,
        "grants_execution_authority": False,
        "execution_allowed": False,
        "auto_import": False,
        "acceptance_granted": False,
        "production_gate": "HOLD",
        "valid": valid,
        "status": status,
        "entry_count": len(entries),
        "excluded_scope_count": excluded_scope_count,
        "counts_by_state": counts_by_state,
        "counts_by_freshness": counts_by_freshness,
        "ambiguous_mappings": ambiguous_mappings,
        "missing_capabilities": sorted(all_missing_caps),
        "findings": sorted_findings,
        "entries": entries,
    }
    return {**body, "view_digest": _canonical_digest(body)}
