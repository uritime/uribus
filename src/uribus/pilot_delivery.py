# SPDX-License-Identifier: Apache-2.0
"""Two-node URI Bus delivery contract: ACK, deduplication, shared correlation ID (PILOT-2N-03).

Builds on the existing UrtLogStore, UriBus, DeadLetterQueue and loopback HTTP
validation without introducing a new transport protocol.  All observations stay
explicitly HOLD with execution_authority=False; missing or unverified ACK is
never reported as success.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
import threading
import time
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
import uuid

from .delivery import DeadLetterQueue
from .live_client import validate_loopback_api_url

PILOT_DELIVERY_SCHEMA = "uritime.uribus.pilot-2n-delivery/v1"
DELIVERY_ACK_SCHEMA = "uritime.uribus.pilot-2n-ack/v1"
VALID_ACK_STATUSES = frozenset({"acknowledged", "duplicate", "unacknowledged"})
FORBIDDEN_SECRET_KEYS = frozenset({
    "password",
    "passwd",
    "secret",
    "client_secret",
    "token",
    "access_token",
    "refresh_token",
    "private_key",
    "api_key",
    "credentials",
})
_URI_RE = re.compile(r"^[a-z][a-z0-9+.-]*://\S+$")
_URTLOG_STATUS_MAP: dict[str, str] = {
    "sent": "ok",
    "acknowledged": "ok",
    "duplicate": "ok",
    "unacknowledged": "unknown",
}


class DeliveryContractError(ValueError):
    """Raised when a delivery request, acknowledgement or URL violates the contract."""


class DeliveryConflictError(DeliveryContractError):
    """Raised when an idempotency_key is reused with a different request or payload."""


def _canonical_json(payload: Any) -> str:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _sha256_prefixed(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_no_secrets(node: Any) -> None:
    if isinstance(node, Mapping):
        for key, value in node.items():
            if isinstance(key, str) and key.lower() in FORBIDDEN_SECRET_KEYS:
                raise DeliveryContractError(f"forbidden secret field in arguments: {key}")
            _check_no_secrets(value)
    elif isinstance(node, (list, tuple)):
        for item in node:
            _check_no_secrets(item)


def _require_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DeliveryContractError(f"{label} must be a non-empty string")
    cleaned = value.strip()
    if any(ch.isspace() for ch in cleaned):
        raise DeliveryContractError(f"{label} must not contain whitespace")
    return cleaned


@dataclass(frozen=True)
class DeliveryRequest:
    """Explicitly correlated request envelope compatible with PLF-26016."""

    request_id: str
    correlation_id: str
    idempotency_key: str
    source_node: str
    target_node: str
    uri: str
    arguments: dict[str, Any] = field(default_factory=dict)
    actor: str = "pilot-2n"
    causation_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "request_id", _require_id(self.request_id, "request_id"))
        object.__setattr__(self, "correlation_id", _require_id(self.correlation_id, "correlation_id"))
        object.__setattr__(self, "idempotency_key", _require_id(self.idempotency_key, "idempotency_key"))
        object.__setattr__(self, "source_node", _require_id(self.source_node, "source_node"))
        object.__setattr__(self, "target_node", _require_id(self.target_node, "target_node"))
        object.__setattr__(self, "actor", _require_id(self.actor, "actor"))
        if self.source_node == self.target_node:
            raise DeliveryContractError("source_node and target_node must differ")
        if not isinstance(self.uri, str) or not _URI_RE.fullmatch(self.uri.strip()):
            raise DeliveryContractError(f"uri must be a valid URI with scheme: {self.uri!r}")
        object.__setattr__(self, "uri", self.uri.strip())
        if self.causation_id is not None:
            object.__setattr__(self, "causation_id", _require_id(self.causation_id, "causation_id"))
        if not isinstance(self.arguments, Mapping):
            raise DeliveryContractError("arguments must be a mapping")
        _check_no_secrets(self.arguments)
        args_copy = json.loads(_canonical_json(dict(self.arguments)))
        object.__setattr__(self, "arguments", args_copy)

    def payload_digest(self) -> str:
        return _sha256_prefixed(
            _canonical_json({
                "uri": self.uri,
                "source_node": self.source_node,
                "target_node": self.target_node,
                "arguments": self.arguments,
                "actor": self.actor,
            })
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": PILOT_DELIVERY_SCHEMA,
            "request_id": self.request_id,
            "correlation_id": self.correlation_id,
            "idempotency_key": self.idempotency_key,
            "source_node": self.source_node,
            "target_node": self.target_node,
            "uri": self.uri,
            "arguments": self.arguments,
            "actor": self.actor,
            "causation_id": self.causation_id,
            "payload_digest": self.payload_digest(),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DeliveryRequest":
        if not isinstance(data, Mapping):
            raise DeliveryContractError("request payload must be a mapping")
        schema = data.get("schema", PILOT_DELIVERY_SCHEMA)
        if schema != PILOT_DELIVERY_SCHEMA:
            raise DeliveryContractError(f"unexpected delivery request schema: {schema!r}")
        req = cls(
            request_id=data.get("request_id", ""),
            correlation_id=data.get("correlation_id", ""),
            idempotency_key=data.get("idempotency_key", ""),
            source_node=data.get("source_node", ""),
            target_node=data.get("target_node", ""),
            uri=data.get("uri", ""),
            arguments=data.get("arguments") or {},
            actor=data.get("actor", "pilot-2n"),
            causation_id=data.get("causation_id"),
        )
        expected_digest = data.get("payload_digest")
        if expected_digest is not None and expected_digest != req.payload_digest():
            raise DeliveryContractError("request payload_digest mismatch")
        return req


@dataclass(frozen=True)
class DeliveryAck:
    """Explicit acknowledgement envelope; unacknowledged never marks success."""

    ack_id: str
    request_id: str
    correlation_id: str
    idempotency_key: str
    target_node: str
    status: str
    acknowledged: bool
    execution_count: int
    response_digest: str
    error: str | None = None
    production_gate: str = "HOLD"
    execution_authority: bool = False

    def __post_init__(self) -> None:
        if self.status not in VALID_ACK_STATUSES:
            raise DeliveryContractError(f"invalid ACK status: {self.status!r}")
        if not isinstance(self.acknowledged, bool):
            raise DeliveryContractError("acknowledged must be a boolean")
        if isinstance(self.execution_count, bool) or not isinstance(self.execution_count, int) or self.execution_count < 0:
            raise DeliveryContractError("execution_count must be a non-negative integer")
        if self.status == "unacknowledged":
            if self.acknowledged is not False:
                raise DeliveryContractError("unacknowledged status must have acknowledged=False")
        else:
            if self.acknowledged is not True:
                raise DeliveryContractError(f"{self.status!r} status must have acknowledged=True")
            if not isinstance(self.ack_id, str) or not self.ack_id.strip():
                raise DeliveryContractError("confirmed ACK requires non-empty ack_id")
            if not isinstance(self.response_digest, str) or not self.response_digest.startswith("sha256:"):
                raise DeliveryContractError("confirmed ACK requires sha256: response_digest")
            if self.execution_count < 1:
                raise DeliveryContractError("confirmed ACK requires execution_count >= 1")
        if not isinstance(self.target_node, str):
            raise DeliveryContractError("ACK target_node must be a string")
        if self.production_gate != "HOLD":
            raise DeliveryContractError("delivery ACK production_gate must be HOLD")
        if self.execution_authority is not False:
            raise DeliveryContractError("delivery ACK cannot grant execution_authority")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": DELIVERY_ACK_SCHEMA,
            "ack_id": self.ack_id,
            "request_id": self.request_id,
            "correlation_id": self.correlation_id,
            "idempotency_key": self.idempotency_key,
            "target_node": self.target_node,
            "status": self.status,
            "acknowledged": self.acknowledged,
            "execution_count": self.execution_count,
            "response_digest": self.response_digest,
            "error": self.error,
            "production_gate": self.production_gate,
            "execution_authority": self.execution_authority,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DeliveryAck":
        if not isinstance(data, Mapping):
            raise DeliveryContractError("ACK payload must be a mapping")
        schema = data.get("schema", DELIVERY_ACK_SCHEMA)
        if schema != DELIVERY_ACK_SCHEMA:
            raise DeliveryContractError(f"unexpected ACK schema: {schema!r}")
        return cls(
            ack_id=str(data.get("ack_id") or ""),
            request_id=str(data.get("request_id") or ""),
            correlation_id=str(data.get("correlation_id") or ""),
            idempotency_key=str(data.get("idempotency_key") or ""),
            target_node=data.get("target_node", ""),
            status=str(data.get("status") or ""),
            acknowledged=data.get("acknowledged"),  # type: ignore[arg-type]
            execution_count=data.get("execution_count", 0),
            response_digest=str(data.get("response_digest") or ""),
            error=data.get("error"),
            production_gate=data.get("production_gate", "HOLD"),
            execution_authority=data.get("execution_authority", False),
        )


def _unacknowledged_ack(request: DeliveryRequest, error: str) -> DeliveryAck:
    return DeliveryAck(
        ack_id="",
        request_id=request.request_id,
        correlation_id=request.correlation_id,
        idempotency_key=request.idempotency_key,
        target_node=request.target_node,
        status="unacknowledged",
        acknowledged=False,
        execution_count=0,
        response_digest="",
        error=error,
    )


class PilotNodeReceiver:
    """Durable receiver backed by an existing UrtLogStore and UriBus."""

    def __init__(self, node_id: str, store: Any, bus: Any) -> None:
        self.node_id = _require_id(node_id, "node_id")
        self.store = store
        self.bus = bus
        self._lock = threading.RLock()
        db_dir = Path(store.state_dir)
        db_dir.mkdir(parents=True, exist_ok=True)
        self.ack_db_path = db_dir / "pilot_delivery_acks.sqlite3"
        self._conn = sqlite3.connect(self.ack_db_path, timeout=10.0, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pilot_2n_delivery_acks (
                    idempotency_key TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL,
                    correlation_id TEXT NOT NULL,
                    payload_digest TEXT NOT NULL,
                    ack_id TEXT NOT NULL UNIQUE,
                    response_digest TEXT NOT NULL,
                    execution_count INTEGER NOT NULL,
                    created_at_s REAL NOT NULL
                )
                """
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> "PilotNodeReceiver":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _record_event(self, status: str, request: DeliveryRequest, *, ack_id: str = "", detail: str = "") -> None:
        self.bus.publish_sensor(
            f"proc://pilot-2n/{self.node_id}/receive",
            status=_URTLOG_STATUS_MAP[status],
            actor=request.actor,
            event_id=f"{request.request_id}-recv-{uuid.uuid4().hex[:12]}",
            readings={
                "schema": PILOT_DELIVERY_SCHEMA,
                "node_id": self.node_id,
                "request_id": request.request_id,
                "correlation_id": request.correlation_id,
                "idempotency_key": request.idempotency_key,
                "ack_id": ack_id,
                "delivery_status": status,
                "detail": detail,
                "production_gate": "HOLD",
                "execution_authority": False,
            },
            metadata={
                "correlation_id": request.correlation_id,
                "request_id": request.request_id,
                "idempotency_key": request.idempotency_key,
                "ack_id": ack_id,
                "target_node": self.node_id,
                "source_node": request.source_node,
            },
            placement_mode="local-only",
            sensitivity="internal",
            evaluate_triggers=False,
        )

    def receive(
        self,
        request: DeliveryRequest,
        handler_fn: Callable[[DeliveryRequest], Any] | None = None,
        *,
        simulate_drop_ack: bool = False,
    ) -> DeliveryAck:
        if request.target_node != self.node_id:
            raise DeliveryContractError(
                f"request target_node {request.target_node!r} does not match receiver {self.node_id!r}"
            )
        digest = request.payload_digest()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM pilot_2n_delivery_acks WHERE idempotency_key = ?",
                (request.idempotency_key,),
            ).fetchone()
            if row is not None:
                if (
                    row["request_id"] != request.request_id
                    or row["correlation_id"] != request.correlation_id
                    or row["payload_digest"] != digest
                ):
                    raise DeliveryConflictError(
                        f"idempotency_key {request.idempotency_key!r} already bound to a different request"
                    )
                self._record_event("duplicate", request, ack_id=row["ack_id"], detail="idempotent replay")
                return DeliveryAck(
                    ack_id=row["ack_id"],
                    request_id=request.request_id,
                    correlation_id=request.correlation_id,
                    idempotency_key=request.idempotency_key,
                    target_node=self.node_id,
                    status="duplicate",
                    acknowledged=True,
                    execution_count=int(row["execution_count"]),
                    response_digest=row["response_digest"],
                )

            if simulate_drop_ack:
                self._record_event("unacknowledged", request, detail="simulated ACK drop")
                return _unacknowledged_ack(request, "simulated ACK drop")

            try:
                if handler_fn is not None:
                    result = handler_fn(request)
                else:
                    result = self.bus.call(
                        request.uri,
                        request.arguments,
                        actor=request.actor,
                        idempotency_key=request.idempotency_key,
                        causation_id=request.causation_id or request.request_id,
                        placement_mode="local-only",
                    )
            except Exception as exc:  # noqa: BLE001 - convert handler failure into unacknowledged ACK
                err = f"{type(exc).__name__}: {exc}"
                self._record_event("unacknowledged", request, detail=err)
                return _unacknowledged_ack(request, err)

            response_digest = _sha256_prefixed(_canonical_json(result))
            ack_id = "ack-" + hashlib.sha256(
                f"{self.node_id}\x00{request.request_id}\x00{request.idempotency_key}".encode("utf-8")
            ).hexdigest()[:24]
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO pilot_2n_delivery_acks (
                        idempotency_key, request_id, correlation_id, payload_digest,
                        ack_id, response_digest, execution_count, created_at_s
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        request.idempotency_key,
                        request.request_id,
                        request.correlation_id,
                        digest,
                        ack_id,
                        response_digest,
                        1,
                        time.time(),
                    ),
                )
            self._record_event("acknowledged", request, ack_id=ack_id, detail="confirmed")
            return DeliveryAck(
                ack_id=ack_id,
                request_id=request.request_id,
                correlation_id=request.correlation_id,
                idempotency_key=request.idempotency_key,
                target_node=self.node_id,
                status="acknowledged",
                acknowledged=True,
                execution_count=1,
                response_digest=response_digest,
            )


class PilotNodeSender:
    """Sender recording dispatch and ACK/unacknowledged evidence in its own UrtLogStore."""

    def __init__(
        self,
        node_id: str,
        store: Any,
        bus: Any,
        *,
        dlq: DeadLetterQueue | None = None,
    ) -> None:
        self.node_id = _require_id(node_id, "node_id")
        self.store = store
        self.bus = bus
        self.dlq = dlq

    def _record_event(self, phase: str, request: DeliveryRequest, *, ack_id: str = "", error: str = "") -> None:
        self.bus.publish_sensor(
            f"proc://pilot-2n/{self.node_id}/send",
            status=_URTLOG_STATUS_MAP[phase],
            actor=request.actor,
            event_id=f"{request.request_id}-send-{uuid.uuid4().hex[:12]}",
            readings={
                "schema": PILOT_DELIVERY_SCHEMA,
                "node_id": self.node_id,
                "target_node": request.target_node,
                "request_id": request.request_id,
                "correlation_id": request.correlation_id,
                "idempotency_key": request.idempotency_key,
                "ack_id": ack_id,
                "delivery_status": phase,
                "error": error,
                "production_gate": "HOLD",
                "execution_authority": False,
            },
            metadata={
                "correlation_id": request.correlation_id,
                "request_id": request.request_id,
                "idempotency_key": request.idempotency_key,
                "ack_id": ack_id,
                "source_node": self.node_id,
                "target_node": request.target_node,
            },
            placement_mode="local-only",
            sensitivity="internal",
            evaluate_triggers=False,
        )

    def _fail(self, request: DeliveryRequest, error: str) -> DeliveryAck:
        self._record_event("unacknowledged", request, error=error)
        if self.dlq is not None:
            self.dlq.dead_letter(
                f"pilot2n.{request.target_node}.delivery",
                request.to_dict(),
                error=error,
                attempts=1,
                message_id=f"dlq-{request.request_id}-{uuid.uuid4().hex[:8]}",
            )
        return _unacknowledged_ack(request, error)

    def deliver(
        self,
        request: DeliveryRequest,
        deliver_fn: Callable[[DeliveryRequest], DeliveryAck | None],
    ) -> DeliveryAck:
        if request.source_node != self.node_id:
            raise DeliveryContractError(
                f"request source_node {request.source_node!r} does not match sender {self.node_id!r}"
            )
        self._record_event("sent", request)
        try:
            ack = deliver_fn(request)
        except Exception as exc:  # noqa: BLE001 - transport error must never report success
            return self._fail(request, f"{type(exc).__name__}: {exc}")

        if ack is None or not isinstance(ack, DeliveryAck):
            return self._fail(request, "missing ACK response")
        if (
            ack.request_id != request.request_id
            or ack.correlation_id != request.correlation_id
            or ack.idempotency_key != request.idempotency_key
            or ack.target_node != request.target_node
        ):
            return self._fail(request, "ACK identity mismatch")
        if not ack.acknowledged:
            return self._fail(request, ack.error or "remote reported unacknowledged")

        self._record_event(ack.status, request, ack_id=ack.ack_id)
        return ack


class LoopbackDeliveryServer:
    """Minimal loopback-only HTTP wrapper around PilotNodeReceiver for isolated tests."""

    def __init__(
        self,
        receiver: PilotNodeReceiver,
        handler_fn: Callable[[DeliveryRequest], Any] | None = None,
        *,
        fail_503_flag: Callable[[], bool] | None = None,
        drop_ack_flag: Callable[[], bool] | None = None,
    ) -> None:
        self.receiver = receiver
        self.handler_fn = handler_fn
        self.fail_503_flag = fail_503_flag
        self.drop_ack_flag = drop_ack_flag

        server_owner = self

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                if self.path != "/pilot-2n/deliver":
                    self.send_response(404)
                    self.end_headers()
                    return
                if server_owner.fail_503_flag is not None and server_owner.fail_503_flag():
                    self.send_response(503)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "service unavailable"}).encode("utf-8"))
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length)
                    req = DeliveryRequest.from_dict(json.loads(raw.decode("utf-8")))
                    drop_ack = bool(server_owner.drop_ack_flag() if server_owner.drop_ack_flag else False)
                    ack = server_owner.receiver.receive(
                        req,
                        handler_fn=server_owner.handler_fn,
                        simulate_drop_ack=drop_ack,
                    )
                    code = 200 if ack.acknowledged else 503
                    body = json.dumps(ack.to_dict()).encode("utf-8")
                except DeliveryConflictError as exc:
                    code = 409
                    body = json.dumps({"error": str(exc)}).encode("utf-8")
                except Exception as exc:  # noqa: BLE001
                    code = 400
                    body = json.dumps({"error": f"{type(exc).__name__}: {exc}"}).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = int(self._httpd.server_address[1])
        self.url = f"http://127.0.0.1:{self.port}/pilot-2n/deliver"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def start(self) -> "LoopbackDeliveryServer":
        self._thread.start()
        return self

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5.0)

    def __enter__(self) -> "LoopbackDeliveryServer":
        return self.start()

    def __exit__(self, *_: Any) -> None:
        self.close()


def send_over_loopback(url: str, request: DeliveryRequest, *, timeout_s: float = 5.0) -> DeliveryAck:
    """POST a DeliveryRequest strictly to a validated plain loopback HTTP URL."""
    safe_url = validate_loopback_api_url(url)
    payload = json.dumps(request.to_dict()).encode("utf-8")
    http_req = Request(
        safe_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(http_req, timeout=timeout_s) as resp:
            status_code = int(resp.status)
            body = resp.read().decode("utf-8")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        return _unacknowledged_ack(request, f"HTTP {exc.code}: {detail}")
    except (URLError, TimeoutError, OSError) as exc:
        return _unacknowledged_ack(request, f"{type(exc).__name__}: {exc}")

    if status_code != 200:
        return _unacknowledged_ack(request, f"HTTP {status_code}")
    try:
        parsed = json.loads(body)
        return DeliveryAck.from_dict(parsed)
    except (ValueError, TypeError) as exc:
        return _unacknowledged_ack(request, f"invalid ACK JSON: {exc}")


__all__ = [
    "DELIVERY_ACK_SCHEMA",
    "DeliveryAck",
    "DeliveryConflictError",
    "DeliveryContractError",
    "DeliveryRequest",
    "FORBIDDEN_SECRET_KEYS",
    "LoopbackDeliveryServer",
    "PILOT_DELIVERY_SCHEMA",
    "PilotNodeReceiver",
    "PilotNodeSender",
    "send_over_loopback",
]
