"""Typed plan events: task priority, documentation gaps and their evidence.

An event is an ordinary URI Bus record. Write it with ``records.write_jsonl``
and page through it with ``subscriptions.DurableSubscriptionStore``; this module
adds only the closed payloads and a projection that rebuilds the state.

Events and projections are data. They grant no authority: the caller decides who
may append to a stream, and nobody is authenticated here.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Mapping

from .enterprise_events import _scan_no_secrets
from .record_builder import build_record

PLAN_EVENT_SCHEMA = "uritime.uribus.plan-event/v1"
PLAN_SNAPSHOT_SCHEMA = "uritime.uribus.plan-projection-snapshot/v1"
_SNAPSHOT_FIELDS = ("schema", "scope", "acked_position", "seen", "state")
PRIORITIES = ("critical", "high", "normal", "low")
# "revision" is the number of accepted changes of the subject before this one.
EVENT_FIELDS: dict[str, tuple[str, ...]] = {
    "plan.priority.changed": ("priority", "revision"),
    "plan.gap.opened": ("context", "criterion"),
    "plan.evidence.recorded": ("gap", "context", "criterion", "source_revision", "digest", "result", "verified_by"),
    "plan.gap.resolved": ("evidence", "source_revision", "revision"),
    "plan.gap.reopened": ("evidence", "source_revision", "revision"),
}
_ACCEPTED_RESULTS = {"plan.gap.resolved": {"met"}, "plan.gap.reopened": {"not_met", "invalidated"}}
_FIELDS = ("schema", "type", "scope", "subject", "actor", "idempotency_key", "data")

_SCOPE = re.compile(r"scope://(?![a-z0-9.-]*\.\.)[a-z0-9](?:[a-z0-9.-]{0,61}[a-z0-9])?(?:/[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?){2,4}")
_GAP = re.compile(r"urn:uritime:gap:[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")
_URI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:[!#-;=?-\[\]_a-z~]{1,500}")
_LINE = re.compile(r"(?=.*\S)[^\x00-\x1f\x7f]{1,400}")
_SHA40 = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"sha256:[0-9a-f]{64}")


class PlanEventError(ValueError):
    """A record is not a valid plan event."""


def _check(pattern: re.Pattern[str], value: Any, label: str) -> None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise PlanEventError(f"invalid {label}")


def _closed(value: Any, fields: tuple[str, ...], label: str) -> None:
    if not isinstance(value, Mapping) or set(value) != set(fields):
        raise PlanEventError(f"{label} requires exactly: {', '.join(fields)}")


_DATA_PATTERNS = {
    "context": _LINE,
    "criterion": _LINE,
    "gap": _GAP,
    "source_revision": _SHA40,
    "digest": _SHA256,
    "verified_by": _URI,
    "evidence": _URI,
}


def validate_plan_event(event: Any) -> dict[str, Any]:
    """Return a copy of a valid payload, or raise :class:`PlanEventError`."""
    _closed(event, _FIELDS, "plan event")
    if event["schema"] != PLAN_EVENT_SCHEMA:
        raise PlanEventError("unsupported plan event schema")
    kind, data = event["type"], event["data"]
    if not isinstance(kind, str) or kind not in EVENT_FIELDS:
        raise PlanEventError("unknown plan event type")
    _closed(data, EVENT_FIELDS[kind], kind)
    _check(_SCOPE, event["scope"], "scope")
    _check(_GAP if kind.startswith("plan.gap.") else _URI, event["subject"], "subject")
    _check(_URI, event["actor"], "actor")
    _check(_LINE, event["idempotency_key"], "idempotency_key")
    for name, pattern in _DATA_PATTERNS.items():
        if name in data:
            _check(pattern, data[name], name)
    if "revision" in data and (type(data["revision"]) is not int or data["revision"] < 0):
        raise PlanEventError("invalid revision")
    if "priority" in data and data["priority"] not in PRIORITIES:
        raise PlanEventError("invalid priority")
    if kind == "plan.evidence.recorded":
        if data["result"] not in ("met", "not_met", "invalidated"):
            raise PlanEventError("invalid result")
        if data["verified_by"] == event["actor"]:
            raise PlanEventError("evidence needs a verifier other than its actor")
    try:
        _scan_no_secrets(event)
    except ValueError as exc:
        raise PlanEventError(str(exc)) from None
    return copy.deepcopy(dict(event))


def plan_event_id(scope: str, idempotency_key: str) -> str:
    """The same key in the same scope always names the same event."""
    digest = hashlib.sha256(json.dumps([scope, idempotency_key]).encode("utf-8")).hexdigest()
    return f"plan-{digest}"


def build_plan_event(
    event_type: str,
    *,
    scope: str,
    subject: str,
    actor: str,
    idempotency_key: str,
    data: Mapping[str, Any],
    at_us: int | None = None,
) -> dict[str, Any]:
    """Build a native record that carries one validated plan event."""
    event = validate_plan_event({
        "schema": PLAN_EVENT_SCHEMA, "type": event_type, "scope": scope, "subject": subject, "actor": actor,
        "idempotency_key": idempotency_key, "data": dict(data) if isinstance(data, Mapping) else data,
    })
    return build_record(
        kind="log", uri=scope, source="uribus.plan", actor=actor, at_us=at_us, log_type=event_type,
        event_id=plan_event_id(scope, idempotency_key), summary=f"{event_type} {subject}",
        metadata={"scope_uri": scope, "plan_event": event},
    )


class PlanProjection:
    """State of one scope, rebuilt from records in stream order.

    ``apply`` returns ``applied``, ``duplicate``, ``ignored`` (not a plan event of
    this scope) or ``rejected:<reason>``. A rejected event changes nothing.
    """

    def __init__(self, scope: str) -> None:
        _check(_SCOPE, scope, "scope")
        self.scope = scope
        self.priorities: dict[str, dict[str, Any]] = {}
        self.gaps: dict[str, dict[str, Any]] = {}
        self.evidence: dict[str, dict[str, Any]] = {}
        self._seen: dict[str, dict[str, Any]] = {}

    def apply(self, record: Mapping[str, Any]) -> str:
        metadata = record.get("metadata") if isinstance(record, Mapping) else None
        raw = metadata.get("plan_event") if isinstance(metadata, Mapping) else None
        if raw is None or (isinstance(raw, Mapping) and raw.get("scope") != self.scope):
            return "ignored"
        try:
            event = validate_plan_event(raw)
        except PlanEventError:
            return "rejected:invalid_event"
        event_id = plan_event_id(event["scope"], event["idempotency_key"])
        if record.get("event_id") != event_id:
            return "rejected:event_id_mismatch"
        if event_id in self._seen:
            return "duplicate" if self._seen[event_id] == event else "rejected:idempotency_conflict"
        reason = self._change(event_id, event)
        if reason:
            return f"rejected:{reason}"
        self._seen[event_id] = event
        return "applied"

    def _change(self, event_id: str, event: dict[str, Any]) -> str | None:
        kind, subject, data = event["type"], event["subject"], event["data"]
        if kind == "plan.priority.changed":
            revision = self.priorities.get(subject, {"revision": 0})["revision"]
            if data["revision"] != revision:
                return "stale_revision"
            self.priorities[subject] = {"priority": data["priority"], "revision": revision + 1, "event_id": event_id}
            return None
        if kind == "plan.evidence.recorded":
            if subject in self.evidence:
                return "evidence_exists"
            self.evidence[subject] = {**data, "event_id": event_id, "position": len(self._seen)}
            return None
        gap = self.gaps.get(subject)
        if kind == "plan.gap.opened":
            if gap is not None:
                return "gap_exists"
            self.gaps[subject] = {**data, "state": "open", "revision": 1, "evidence": None,
                                  "source_revision": None, "position": len(self._seen)}
            return None
        if gap is None:
            return "unknown_gap"
        return self._move_gap(gap, subject, kind, data)

    def _move_gap(self, gap: dict[str, Any], subject: str, kind: str, data: dict[str, Any]) -> str | None:
        if data["revision"] != gap["revision"]:
            return "stale_revision"
        closing = kind == "plan.gap.resolved"
        if closing == (gap["state"] == "resolved"):
            return "wrong_state"
        evidence = self.evidence.get(data["evidence"])
        if evidence is None:
            return "missing_evidence"
        if (evidence["gap"], evidence["context"], evidence["criterion"]) != (subject, gap["context"], gap["criterion"]):
            return "evidence_for_other_gap"
        if evidence["source_revision"] != data["source_revision"]:
            return "evidence_for_other_revision"
        if evidence["position"] < gap["position"]:
            return "evidence_too_old"
        if evidence["result"] not in _ACCEPTED_RESULTS[kind]:
            return "evidence_does_not_support"
        gap.update(state="resolved" if closing else "reopened", revision=gap["revision"] + 1,
                   evidence=data["evidence"], source_revision=data["source_revision"], position=len(self._seen))
        return None

    def to_dict(self) -> dict[str, Any]:
        """A detached, JSON-ready copy of the current state."""
        def public(items: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
            return {key: {k: v for k, v in items[key].items() if k != "position"} for key in sorted(items)}

        return {"schema": "uritime.uribus.plan-projection/v1", "scope": self.scope, "authority": "none",
                "priorities": public(self.priorities), "gaps": public(self.gaps), "evidence": public(self.evidence)}

    def to_snapshot(self, *, acked_position: int | None = None) -> dict[str, Any]:
        """Return a JSON-ready snapshot preserving applied events and cursor position."""
        if acked_position is not None and (type(acked_position) is not int or acked_position < 0):
            raise PlanEventError("invalid acked_position")
        return {
            "schema": PLAN_SNAPSHOT_SCHEMA,
            "scope": self.scope,
            "acked_position": acked_position,
            "seen": [[event_id, copy.deepcopy(event)] for event_id, event in self._seen.items()],
            "state": self.to_dict(),
        }

    @classmethod
    def from_snapshot(
        cls,
        snapshot: Mapping[str, Any],
        *,
        expected_scope: str | None = None,
    ) -> tuple["PlanProjection", int | None]:
        """Rebuild and verify a projection from a snapshot, failing closed on any drift."""
        _closed(snapshot, _SNAPSHOT_FIELDS, "plan projection snapshot")
        if snapshot["schema"] != PLAN_SNAPSHOT_SCHEMA:
            raise PlanEventError("unsupported plan projection snapshot schema")
        scope = snapshot["scope"]
        _check(_SCOPE, scope, "scope")
        if expected_scope is not None and scope != expected_scope:
            raise PlanEventError("snapshot scope mismatch")
        acked_position = snapshot["acked_position"]
        if acked_position is not None and (type(acked_position) is not int or acked_position < 0):
            raise PlanEventError("invalid acked_position")
        seen = snapshot["seen"]
        if not isinstance(seen, list):
            raise PlanEventError("snapshot seen must be a list")
        projection = cls(scope)
        for item in seen:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                raise PlanEventError("snapshot seen entry must be [event_id, event]")
            event_id, raw_event = item
            if not isinstance(event_id, str):
                raise PlanEventError("snapshot event_id must be a string")
            event = validate_plan_event(raw_event)
            if event["scope"] != scope:
                raise PlanEventError("snapshot event scope mismatch")
            if plan_event_id(event["scope"], event["idempotency_key"]) != event_id:
                raise PlanEventError("snapshot event_id mismatch")
            if event_id in projection._seen:
                raise PlanEventError("duplicate event_id in snapshot")
            reason = projection._change(event_id, event)
            if reason:
                raise PlanEventError(f"snapshot event rejected:{reason}")
            projection._seen[event_id] = event
        if projection.to_dict() != snapshot["state"]:
            raise PlanEventError("snapshot state mismatch")
        return projection, acked_position


def commit_plan_checkpoint(
    store: Any,
    consumer_id: str,
    stream: str,
    position: int,
    projection: PlanProjection,
    *,
    at_s: float | None = None,
) -> Any:
    """Persist ``projection`` and advance ``store`` cursor atomically in one SQLite transaction."""
    payload = json.dumps(
        projection.to_snapshot(acked_position=position),
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
    )
    return store.ack_with_state(consumer_id, stream, position, payload, at_s=at_s)


def restore_plan_projection(
    store: Any,
    consumer_id: str,
    stream: str,
    scope: str,
) -> tuple[PlanProjection, Any]:
    """Restore ``PlanProjection`` paired with ``store`` cursor; fail closed if state is missing or mismatched."""
    _check(_SCOPE, scope, "scope")
    cursor = store.cursor(consumer_id, stream)
    saved = store.load_state(consumer_id, stream)
    if cursor is None:
        if saved is not None:
            raise PlanEventError("projection snapshot exists without cursor")
        return PlanProjection(scope), None
    if saved is None:
        if cursor.acked_position >= 0:
            raise PlanEventError("projection snapshot missing for non-empty cursor")
        return PlanProjection(scope), cursor
    saved_position, raw_json = saved
    if saved_position != cursor.acked_position:
        raise PlanEventError("projection snapshot cursor mismatch")
    try:
        snapshot = json.loads(raw_json)
    except (TypeError, ValueError) as exc:
        raise PlanEventError("corrupt projection snapshot JSON") from exc
    projection, snap_position = PlanProjection.from_snapshot(snapshot, expected_scope=scope)
    if snap_position != cursor.acked_position:
        raise PlanEventError("projection snapshot cursor mismatch")
    return projection, cursor


__all__ = [
    "EVENT_FIELDS",
    "PLAN_EVENT_SCHEMA",
    "PLAN_SNAPSHOT_SCHEMA",
    "PRIORITIES",
    "PlanEventError",
    "PlanProjection",
    "build_plan_event",
    "commit_plan_checkpoint",
    "plan_event_id",
    "restore_plan_projection",
    "validate_plan_event",
]
