"""Canonical 5-mode record builder shared by URI Bus producers.

The builder is schema-neutral: it emits UriBus v1 by default, or the original
URTLog v2 envelope when ``schema=LEGACY_RECORD_SCHEMA`` is requested. A producer
can pass its own redaction callable, so the package does not depend on any one
application's secret policy.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable, Iterable, Mapping

from .records import LEGACY_RECORD_SCHEMA, URIBUS_RECORD_SCHEMA
from .time import format_us, now_us, time_path
from .uri import parse_uri_parts

DSL_KIND_PREFIXES = {
    "log": "LOG",
    "intent": "PLAN",
    "template": "TEMPLATE",
    "trigger": "TRIGGER",
    "sensor": "SENSOR",
    "contract": "CONTRACT",
}
DEFAULT_STATUS_BY_KIND = {
    "log": "succeeded",
    "intent": "planned",
    "template": "active",
    "trigger": "armed",
    "sensor": "ok",
    "contract": "proposed",
}
_DEFAULT_STAGE = {
    "intent": "commissioned",
    "template": "defined",
    "trigger": "armed",
    "sensor": "observed",
    "contract": "defined",
    "log": "completed",
}
_DEFAULT_LOG_TYPE = {
    "intent": "lifecycle",
    "log": "lifecycle",
    "template": "template",
    "trigger": "trigger",
    "sensor": "sensor",
    "contract": "contract",
}
_DEFAULT_ANCHOR = {"template": "template", "trigger": "reactive", "sensor": "sensor"}

_CONTRACT_DIGEST_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")


def _contract_clause(metadata: Mapping[str, Any] | None) -> tuple[str, str]:
    """Build the inert CONTRACT block and return (clause, contract_id)."""
    contract = (metadata or {}).get("contract")
    if not isinstance(contract, Mapping):
        raise ValueError("CONTRACT records require metadata['contract']")
    contract_id = contract.get("id")
    if not isinstance(contract_id, str) or not contract_id.strip():
        raise ValueError("CONTRACT records require a non-empty contract id")
    digest = contract.get("digest")
    if not isinstance(digest, str) or not _CONTRACT_DIGEST_RE.fullmatch(digest.strip()):
        raise ValueError("CONTRACT records require a sha256 digest")
    parties = contract.get("parties")
    if isinstance(parties, str):
        parties = [part.strip() for part in parties.split("|") if part.strip()]
    if not isinstance(parties, (list, tuple)) or not parties or any(not str(p).strip() for p in parties):
        raise ValueError("CONTRACT records require at least one party")
    terms = contract.get("terms", ())
    if isinstance(terms, str):
        terms = [] if terms.strip().lower() == "none" else [part.strip() for part in terms.split("|") if part.strip()]
    if not isinstance(terms, (list, tuple)):
        raise ValueError("CONTRACT terms must be a list or pipe-separated string")
    parts = [f"id={contract_id.strip()}", f"digest={digest.strip().lower()}"]
    parts.append("parties=" + "|".join(str(party).strip() for party in parties))
    if terms:
        parts.append("terms=" + "|".join(str(term).strip() for term in terms))
    for key in ("effective", "expires", "supersedes"):
        value = contract.get(key)
        if value:
            parts.append(f"{key}={value}")
    return " CONTRACT(" + ", ".join(parts) + ")", contract_id.strip()


def normalize_ref(ref: str | Mapping[str, Any], *, planned: bool) -> dict[str, Any]:
    if isinstance(ref, Mapping):
        urn = str(ref.get("urn") or "").strip()
        role = str(ref.get("role") or "primary")
        sensitivity = str(ref.get("sensitivity") or "internal")
    else:
        urn = str(ref).strip()
        role = "primary"
        sensitivity = "internal"
    return {
        "urn": urn,
        "role": role,
        "digest": None,
        "sensitivity": sensitivity,
        "planned": planned,
    }


_normalize_ref = normalize_ref  # compatibility alias for earlier imports


def _redact(value: Any, redact: Callable[[str], str] | None) -> Any:
    if redact is None:
        return value
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_redact(item, redact) for item in value]
    if isinstance(value, dict):
        return {str(key): _redact(item, redact) for key, item in value.items()}
    return value


def build_record(
    *,
    kind: str,
    uri: str,
    status: str | None = None,
    summary: str = "",
    source: str = "uribus",
    inputs: Iterable[str | Mapping[str, Any]] = (),
    outputs: Iterable[str | Mapping[str, Any]] = (),
    run_id: str | None = None,
    parent_run_id: str | None = None,
    causation_id: str | None = None,
    stage: str | None = None,
    log_type: str | None = None,
    metadata: Mapping[str, Any] | None = None,
    actor: str = "uribus",
    anchor: str | None = None,
    at_us: int | None = None,
    event_id: str | None = None,
    schema: str = URIBUS_RECORD_SCHEMA,
    redact: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Build a canonical 5-mode record compatible with ``urtlog.dsl``."""
    if schema not in {URIBUS_RECORD_SCHEMA, LEGACY_RECORD_SCHEMA}:
        raise ValueError(f"Unsupported record schema: {schema!r}")
    norm_kind = kind.strip().lower()
    if norm_kind == "plan":
        norm_kind = "intent"
    elif norm_kind == "flow":
        norm_kind = "template"
    if norm_kind not in DSL_KIND_PREFIXES:
        raise ValueError(f"Unsupported UriBus kind: {kind!r}")

    contract_clause = ""
    contract_id = None
    if norm_kind == "contract":
        contract_clause, contract_id = _contract_clause(metadata)

    eff_status = (status or DEFAULT_STATUS_BY_KIND[norm_kind]).strip().lower()
    eff_at = now_us() if at_us is None else int(at_us)
    eff_anchor = anchor if anchor is not None else _DEFAULT_ANCHOR.get(norm_kind)
    eff_stage = stage or (
        "fired" if norm_kind == "trigger" and eff_status == "fired" else
        "started" if norm_kind == "log" and eff_status == "started" else
        "completed" if norm_kind == "contract" and eff_status in {"superseded", "revoked", "expired", "canceled"} else
        "ratified" if norm_kind == "contract" and eff_status == "active" else
        _DEFAULT_STAGE[norm_kind]
    )
    eff_log_type = log_type or _DEFAULT_LOG_TYPE[norm_kind]
    planned = norm_kind in {"intent", "template"}
    uri_obj = parse_uri_parts(uri)
    in_refs = [normalize_ref(ref, planned=planned) for ref in inputs]
    out_refs = [normalize_ref(ref, planned=planned) for ref in outputs]
    identifier = event_id or (
        "evt-"
        + hashlib.sha256(
            json.dumps(
                {
                    "kind": norm_kind,
                    "uri": uri_obj["raw"],
                    "at_us": eff_at,
                    "run": run_id,
                    "cause": causation_id,
                    "status": eff_status,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()[:16]
    )

    at_iso = format_us(eff_at)
    prefix = DSL_KIND_PREFIXES[norm_kind]
    urt_parts = [f"at={at_iso}"]
    if eff_anchor:
        urt_parts.append(f"anchor={eff_anchor}")
    in_str = ", ".join(ref["urn"] for ref in in_refs) if in_refs else "none"
    out_str = ", ".join(ref["urn"] for ref in out_refs) if out_refs else "none"
    dsl = (
        f"{prefix} URT({', '.join(urt_parts)}) URI({uri_obj['raw']}) "
        f"URN_IN({in_str}) URN_OUT({out_str}) STATUS({eff_status}){contract_clause}"
    )
    clean_summary = redact(summary) if redact is not None else summary
    clean_metadata = _redact(dict(metadata or {}), redact)

    return {
        "schema": schema,
        "event_id": identifier,
        "kind": norm_kind,
        "source": source,
        "urt": {
            "kind": "relative" if eff_anchor else "instant",
            "at": at_iso,
            "at_us": eff_at,
            "time_path": time_path(eff_at),
            "start": None,
            "end": None,
            "step_seconds": 0,
            "anchor": eff_anchor,
            "tzid": "UTC",
            "urt_uri": f"urt:v1:instant:{at_iso}",
        },
        "uri": uri_obj,
        "inputs": in_refs,
        "outputs": out_refs,
        "status": eff_status,
        "stage": eff_stage,
        "log_type": eff_log_type,
        "log_urn": None,
        "run_id": run_id,
        "parent_run_id": parent_run_id,
        "call_path": f"/{run_id}/{eff_stage}" if run_id else f"/{identifier}",
        "custody": {
            "commissioned_by": actor,
            "delegation_chain": [],
            "executed_by": actor,
            "recipients": [],
        },
        "repository": None,
        "actor": actor,
        "sensitivity": "internal",
        "owner_principal": actor,
        "causation_id": causation_id,
        "summary": clean_summary or (f"CONTRACT {contract_id}" if contract_id else f"{prefix} {uri_obj['raw']}"),
        "metadata": clean_metadata,
        "dsl": dsl,
    }
