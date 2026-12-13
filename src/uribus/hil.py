"""Human-in-the-Loop (HiL) actor attribution, custody normalization, and timeline projection."""

from __future__ import annotations

import re
from typing import Any, Callable, Iterable, Mapping

from .record_builder import build_record
from .records import URIBUS_RECORD_SCHEMA, normalize_record, record_time_us
from .time import format_us

HIL_TIMELINE_SCHEMA = "uritime.uribus.hil-timeline/v1"
HIL_STATUSES = frozenset({"awaiting_human", "approved", "rejected", "deployed"})
HIL_STAGES = frozenset({"awaiting_human", "human_decided", "dispatched", "deployed", "verified"})
CANONICAL_ACTOR_RE = re.compile(r"^[a-z][a-z0-9-]*:[A-Za-z0-9_.:-]+$")

_STATUS_TO_STAGE = {
    "awaiting_human": "awaiting_human",
    "approved": "human_decided",
    "rejected": "human_decided",
    "started": "dispatched",
    "deployed": "deployed",
    "succeeded": "verified",
}


def validate_actor(actor: str) -> str:
    """Validate canonical `<kind>:<name>` actor attribution."""
    text = str(actor or "").strip()
    if not CANONICAL_ACTOR_RE.fullmatch(text):
        raise ValueError(f"Invalid canonical actor {actor!r}; expected '<kind>:<name>'")
    return text


def actor_kind_of(actor: str | None) -> str:
    """Return the actor kind prefix (e.g. 'human', 'agent', 'executor', 'verifier')."""
    text = str(actor or "").strip()
    if ":" not in text:
        return "unknown"
    prefix = text.split(":", 1)[0].strip()
    return prefix or "unknown"


def normalize_custody(custody: Mapping[str, Any] | None, *, actor: str) -> dict[str, Any]:
    """Normalize SOA/POA/URN custody mapping without dropping delegation details."""
    clean_actor = validate_actor(actor)
    raw = dict(custody) if isinstance(custody, Mapping) else {}
    chain = [str(item).strip() for item in (raw.get("delegation_chain") or ()) if str(item).strip()]
    recipients = [str(item).strip() for item in (raw.get("recipients") or ()) if str(item).strip()]
    commissioned_by = str(raw.get("commissioned_by") or clean_actor).strip() or clean_actor
    executed_by = str(raw.get("executed_by") or clean_actor).strip() or clean_actor
    return {
        "commissioned_by": commissioned_by,
        "delegation_chain": chain,
        "executed_by": executed_by,
        "recipients": recipients,
    }


def infer_hil_stage(status: str, *, kind: str = "log") -> str | None:
    """Map HiL log status to the default lifecycle stage."""
    norm_kind = str(kind or "log").strip().lower()
    norm_status = str(status or "").strip().lower()
    if norm_kind != "log":
        return None
    return _STATUS_TO_STAGE.get(norm_status)


def build_hil_record(
    *,
    uri: str,
    status: str,
    actor: str,
    kind: str = "log",
    stage: str | None = None,
    custody: Mapping[str, Any] | None = None,
    run_id: str | None = None,
    parent_run_id: str | None = None,
    causation_id: str | None = None,
    step_id: str | None = None,
    request_id: str | None = None,
    receipt_id: str | None = None,
    summary: str = "",
    source: str = "uribus",
    inputs: Iterable[str | Mapping[str, Any]] = (),
    outputs: Iterable[str | Mapping[str, Any]] = (),
    metadata: Mapping[str, Any] | None = None,
    at_us: int | None = None,
    event_id: str | None = None,
    schema: str = URIBUS_RECORD_SCHEMA,
    redact: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Build a canonical UriBus record carrying HiL status, actor kind, and custody."""
    clean_actor = validate_actor(actor)
    eff_stage = stage or infer_hil_stage(status, kind=kind)
    meta = dict(metadata or {})
    if step_id is not None:
        meta["step_id"] = step_id
    if request_id is not None:
        meta["request_id"] = request_id
    if receipt_id is not None:
        meta["receipt_id"] = receipt_id
    meta.setdefault("hil_status", str(status).strip().lower())
    if eff_stage:
        meta.setdefault("hil_stage", eff_stage)

    rec = build_record(
        kind=kind,
        uri=uri,
        status=status,
        summary=summary,
        source=source,
        inputs=inputs,
        outputs=outputs,
        run_id=run_id,
        parent_run_id=parent_run_id,
        causation_id=causation_id,
        stage=eff_stage,
        metadata=meta,
        actor=clean_actor,
        at_us=at_us,
        event_id=event_id,
        schema=schema,
        redact=redact,
    )
    norm_custody = normalize_custody(custody, actor=clean_actor)
    rec["custody"] = norm_custody
    rec["owner_principal"] = norm_custody["commissioned_by"]
    rec["actor_kind"] = actor_kind_of(clean_actor)
    return rec


def hil_actor_timeline(
    records: Iterable[Mapping[str, Any]],
    *,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Project chronological per-actor HiL activity, custody, and deployed state."""
    indexed: list[tuple[int, int, dict[str, Any]]] = []
    for idx, raw in enumerate(records):
        rec = normalize_record(raw, strict=False)
        if run_id is not None and str(rec.get("run_id") or "") != run_id:
            continue
        at_us = record_time_us(rec) or 0
        indexed.append((at_us, idx, rec))
    indexed.sort(key=lambda item: (item[0], item[1]))

    events: list[dict[str, Any]] = []
    actors_observed: list[str] = []
    seen_actors: set[str] = set()
    pending_steps: dict[str, bool] = {}

    for at_us, _idx, rec in indexed:
        meta = rec.get("metadata") if isinstance(rec.get("metadata"), Mapping) else {}
        actor = str(rec.get("actor") or "").strip() or "unknown"
        if actor not in seen_actors:
            seen_actors.add(actor)
            actors_observed.append(actor)
        status = str(meta.get("hil_status") or rec.get("status") or "").strip().lower()
        stage = str(meta.get("hil_stage") or rec.get("stage") or "").strip().lower()
        step_id = meta.get("step_id")
        step_key = str(step_id) if step_id is not None else str(rec.get("uri") or "")
        if status == "awaiting_human" or stage == "awaiting_human":
            pending_steps[step_key] = True
        elif status in {"approved", "rejected", "deployed", "succeeded", "failed", "canceled"} or stage in {
            "human_decided",
            "deployed",
            "verified",
        }:
            pending_steps[step_key] = False

        raw_custody = rec.get("custody") if isinstance(rec.get("custody"), Mapping) else {}
        custody_view = {
            "commissioned_by": raw_custody.get("commissioned_by"),
            "executed_by": raw_custody.get("executed_by"),
            "delegation_chain": list(raw_custody.get("delegation_chain") or ()),
        }
        uri_val = rec.get("uri") if isinstance(rec.get("uri"), str) else rec.get("uri_raw")
        events.append(
            {
                "event_id": rec.get("event_id") or "",
                "at_us": at_us,
                "urt_at": rec.get("urt_at") or (format_us(at_us) if at_us else None),
                "actor": actor,
                "actor_kind": rec.get("actor_kind") or actor_kind_of(actor),
                "kind": rec.get("kind") or "",
                "status": status,
                "stage": stage,
                "step_id": step_id,
                "request_id": meta.get("request_id"),
                "receipt_id": meta.get("receipt_id"),
                "causation_id": rec.get("causation_id"),
                "custody": custody_view,
                "uri": uri_val,
                "summary": rec.get("summary") or "",
            }
        )

    deployed = any(ev["status"] == "deployed" or ev["stage"] == "deployed" for ev in events)
    verified = any(ev["stage"] == "verified" and ev["status"] == "succeeded" for ev in events)
    awaiting_human = any(pending_steps.values())
    return {
        "schema": HIL_TIMELINE_SCHEMA,
        "run_id": run_id,
        "deployed": deployed,
        "verified": verified,
        "awaiting_human": awaiting_human,
        "actors_observed": actors_observed,
        "event_count": len(events),
        "events": events,
    }
