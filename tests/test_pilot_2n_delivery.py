# SPDX-License-Identifier: Apache-2.0
"""Isolated and two-process loopback tests for PILOT-2N-03 (PLF-44699)."""
from __future__ import annotations

import json
import multiprocessing
from contextlib import closing
from pathlib import Path

import pytest

from uribus import UriBus, UrtLogStore
from uribus.delivery import DeadLetterQueue
from uribus.pilot_delivery import (
    DELIVERY_ACK_SCHEMA,
    DeliveryAck,
    DeliveryConflictError,
    DeliveryContractError,
    DeliveryRequest,
    LoopbackDeliveryServer,
    PILOT_DELIVERY_SCHEMA,
    PilotNodeReceiver,
    PilotNodeSender,
    send_over_loopback,
)


def _sample_request(**overrides) -> DeliveryRequest:
    data = {
        "request_id": "req-pilot-001",
        "correlation_id": "urn:correlation:pilot-2n:0001",
        "idempotency_key": "idem-pilot-001",
        "source_node": "nvidia",
        "target_node": "heyasa-mini-pc",
        "uri": "proc://pilot-2n/echo/run",
        "arguments": {"step": "observe"},
    }
    data.update(overrides)
    return DeliveryRequest(**data)


def _loopback_worker(
    store_dir: str,
    fail_flag_path: str,
    counter_path: str,
    ready_q: multiprocessing.Queue,
    stop_ev: multiprocessing.Event,
) -> None:
    count_file = Path(counter_path)
    flag_file = Path(fail_flag_path)

    def handle(req: DeliveryRequest) -> dict:
        prev = int(count_file.read_text(encoding="utf-8")) if count_file.exists() else 0
        count_file.write_text(str(prev + 1), encoding="utf-8")
        return {"ok": True, "uri": req.uri, "correlation_id": req.correlation_id}

    with UrtLogStore(store_dir) as recv_store:
        recv_bus = UriBus(recv_store)
        try:
            with PilotNodeReceiver("heyasa-mini-pc", recv_store, recv_bus) as receiver:
                with LoopbackDeliveryServer(
                    receiver,
                    handler_fn=handle,
                    fail_503_flag=lambda: flag_file.exists(),
                ) as server:
                    ready_q.put(server.url)
                    stop_ev.wait(timeout=15.0)
        finally:
            recv_bus.close()


def test_isolated_two_store_delivery_preserves_correlation_and_ack(tmp_path: Path) -> None:
    calls: list[str] = []
    with UrtLogStore(tmp_path / "sender") as s_store, UrtLogStore(tmp_path / "receiver") as r_store:
        s_bus = UriBus(s_store)
        r_bus = UriBus(r_store)
        try:
            with PilotNodeReceiver("heyasa-mini-pc", r_store, r_bus) as receiver:
                sender = PilotNodeSender("nvidia", s_store, s_bus)
                req = _sample_request()
                ack = sender.deliver(
                    req,
                    lambda r: receiver.receive(
                        r,
                        handler_fn=lambda x: (calls.append(x.correlation_id), {"echo": x.arguments})[1],
                    ),
                )
        finally:
            s_bus.close()
            r_bus.close()

    assert calls == ["urn:correlation:pilot-2n:0001"]
    assert ack.status == "acknowledged"
    assert ack.acknowledged is True
    assert ack.execution_count == 1
    assert ack.correlation_id == req.correlation_id
    assert ack.request_id == req.request_id
    assert ack.ack_id.startswith("ack-")
    assert ack.response_digest.startswith("sha256:")
    assert ack.production_gate == "HOLD"
    assert ack.execution_authority is False
    assert ack.to_dict()["schema"] == DELIVERY_ACK_SCHEMA
    assert req.to_dict()["schema"] == PILOT_DELIVERY_SCHEMA
    assert (tmp_path / "sender" / "events.jsonl").is_file()
    assert (tmp_path / "receiver" / "events.jsonl").is_file()


def test_deduplication_persists_across_store_restarts(tmp_path: Path) -> None:
    calls: list[str] = []
    req = _sample_request()

    with UrtLogStore(tmp_path / "receiver") as r_store:
        r_bus = UriBus(r_store)
        try:
            with PilotNodeReceiver("heyasa-mini-pc", r_store, r_bus) as receiver:
                first = receiver.receive(req, handler_fn=lambda x: (calls.append(x.request_id), {"n": 1})[1])
        finally:
            r_bus.close()

    with UrtLogStore(tmp_path / "receiver") as r_store2:
        r_bus2 = UriBus(r_store2)
        try:
            with PilotNodeReceiver("heyasa-mini-pc", r_store2, r_bus2) as receiver2:
                replay = receiver2.receive(req, handler_fn=lambda x: (calls.append(x.request_id), {"n": 2})[1])
        finally:
            r_bus2.close()

    assert calls == ["req-pilot-001"]
    assert first.status == "acknowledged"
    assert replay.status == "duplicate"
    assert replay.acknowledged is True
    assert replay.execution_count == 1
    assert replay.ack_id == first.ack_id
    assert replay.response_digest == first.response_digest


def test_idempotency_conflict_fails_closed(tmp_path: Path) -> None:
    calls = 0

    def run_once(r: DeliveryRequest) -> dict:
        nonlocal calls
        calls += 1
        return {"ok": True}

    with UrtLogStore(tmp_path / "receiver") as r_store:
        r_bus = UriBus(r_store)
        try:
            with PilotNodeReceiver("heyasa-mini-pc", r_store, r_bus) as receiver:
                receiver.receive(_sample_request(), handler_fn=run_once)
                with pytest.raises(DeliveryConflictError):
                    receiver.receive(_sample_request(arguments={"step": "tampered"}), handler_fn=run_once)
                with pytest.raises(DeliveryConflictError):
                    receiver.receive(_sample_request(correlation_id="urn:other"), handler_fn=run_once)
        finally:
            r_bus.close()
    assert calls == 1


def test_missing_or_dropped_ack_never_reports_success_and_records_dlq(tmp_path: Path) -> None:
    req = _sample_request()
    with (
        UrtLogStore(tmp_path / "sender") as s_store,
        UrtLogStore(tmp_path / "receiver") as r_store,
        DeadLetterQueue(tmp_path / "dlq.sqlite3") as dlq,
    ):
        s_bus = UriBus(s_store)
        r_bus = UriBus(r_store)
        try:
            with PilotNodeReceiver("heyasa-mini-pc", r_store, r_bus) as receiver:
                sender = PilotNodeSender("nvidia", s_store, s_bus, dlq=dlq)
                dropped = sender.deliver(
                    req,
                    lambda r: receiver.receive(r, handler_fn=lambda _x: {"ok": True}, simulate_drop_ack=True),
                )
                assert dropped.status == "unacknowledged"
                assert dropped.acknowledged is False
                assert dropped.execution_count == 0
                assert len(dlq.list_dead()) == 1

                def boom(_x: DeliveryRequest) -> None:
                    raise RuntimeError("handler failed")

                failed = sender.deliver(req, lambda r: receiver.receive(r, handler_fn=boom))
                assert failed.status == "unacknowledged"
                assert failed.acknowledged is False
                assert len(dlq.list_dead()) == 2

                mismatch = sender.deliver(
                    req,
                    lambda _r: DeliveryAck(
                        ack_id="ack-wrong",
                        request_id="req-other",
                        correlation_id=req.correlation_id,
                        idempotency_key=req.idempotency_key,
                        target_node=req.target_node,
                        status="acknowledged",
                        acknowledged=True,
                        execution_count=1,
                        response_digest="sha256:" + "0" * 64,
                    ),
                )
                assert mismatch.status == "unacknowledged"
                assert mismatch.acknowledged is False
                assert "mismatch" in (mismatch.error or "")

                recovered = sender.deliver(req, lambda r: receiver.receive(r, handler_fn=lambda _x: {"ok": True}))
                assert recovered.status == "acknowledged"
                assert recovered.acknowledged is True
                assert recovered.execution_count == 1
        finally:
            s_bus.close()
            r_bus.close()


@pytest.mark.parametrize("duplicate", [False, True], ids=["first", "duplicate"])
@pytest.mark.parametrize("target", [None, "other-node", 1], ids=["missing", "different", "non-string"])
def test_ack_requires_exact_destination_before_success(tmp_path: Path, duplicate: bool, target: object) -> None:
    req = _sample_request(target_node="1")
    calls = []

    def handle(request: DeliveryRequest) -> dict:
        calls.append(request.request_id)
        return {"ok": True}

    with (
        UrtLogStore(tmp_path / "sender") as source,
        UrtLogStore(tmp_path / "receiver") as destination,
        closing(UriBus(source)) as source_bus,
        closing(UriBus(destination)) as destination_bus,
        PilotNodeReceiver(req.target_node, destination, destination_bus) as receiver,
        DeadLetterQueue(tmp_path / "dlq.sqlite3") as dlq,
    ):
        sender = PilotNodeSender(req.source_node, source, source_bus, dlq=dlq)
        first = receiver.receive(req, handler_fn=handle)
        reply = receiver.receive(req, handler_fn=handle) if duplicate else first
        assert reply.status == ("duplicate" if duplicate else "acknowledged")
        payload = reply.to_dict()
        if target is None:
            del payload["target_node"]
        else:
            payload["target_node"] = target

        failed = sender.deliver(req, lambda _: DeliveryAck.from_dict(payload))
        assert failed.status == "unacknowledged"
        assert failed.acknowledged is False
        assert failed.ack_id == failed.response_digest == ""
        assert failed.target_node == req.target_node
        assert failed.production_gate == "HOLD"
        assert failed.execution_authority is False
        assert len(dlq.list_dead()) == 1

        replay = sender.deliver(req, lambda r: receiver.receive(r, handler_fn=handle))
        assert replay.status == "duplicate"
        assert replay.ack_id == first.ack_id
        assert replay.response_digest == first.response_digest
        assert replay.execution_count == 1
        assert len(dlq.list_dead()) == 1

    assert calls == [req.request_id]
    with (tmp_path / "sender" / "events.jsonl").open(encoding="utf-8") as events:
        rows = [json.loads(line)["metadata"]["readings"] for line in events]
    assert [row["delivery_status"] for row in rows] == ["sent", "unacknowledged", "sent", "duplicate"]
    assert [row["ack_id"] for row in rows] == ["", "", "", first.ack_id]
    assert all(row["target_node"] == req.target_node for row in rows)


@pytest.mark.parametrize("gate", ["GO", "", None])
def test_ack_cannot_override_production_hold(gate: str | None) -> None:
    ack = DeliveryAck(
        ack_id="ack-test",
        request_id="r",
        correlation_id="c",
        idempotency_key="i",
        target_node="receiver",
        status="acknowledged",
        acknowledged=True,
        execution_count=1,
        response_digest="sha256:" + "0" * 64,
    )
    with pytest.raises(DeliveryContractError, match="production_gate"):
        DeliveryAck.from_dict({**ack.to_dict(), "production_gate": gate})


def test_two_process_loopback_delivery_dedup_and_503(tmp_path: Path) -> None:
    ctx = multiprocessing.get_context("spawn")
    ready_q: multiprocessing.Queue = ctx.Queue()
    stop_ev = ctx.Event()
    fail_flag = tmp_path / "fail_503"
    counter_file = tmp_path / "exec_count.txt"
    proc = ctx.Process(
        target=_loopback_worker,
        args=(str(tmp_path / "recv_proc"), str(fail_flag), str(counter_file), ready_q, stop_ev),
    )
    proc.start()
    try:
        url = ready_q.get(timeout=10.0)
        with UrtLogStore(tmp_path / "send_proc") as s_store, DeadLetterQueue(tmp_path / "dlq.sqlite3") as dlq:
            s_bus = UriBus(s_store)
            try:
                sender = PilotNodeSender("nvidia", s_store, s_bus, dlq=dlq)
                req = _sample_request()

                first = sender.deliver(req, lambda r: send_over_loopback(url, r))
                assert first.status == "acknowledged"
                assert first.acknowledged is True
                assert first.correlation_id == req.correlation_id
                assert first.execution_count == 1

                dup = sender.deliver(req, lambda r: send_over_loopback(url, r))
                assert dup.status == "duplicate"
                assert dup.acknowledged is True
                assert dup.ack_id == first.ack_id
                assert int(counter_file.read_text(encoding="utf-8")) == 1

                fail_flag.write_text("1", encoding="utf-8")
                req2 = _sample_request(request_id="req-pilot-002", idempotency_key="idem-pilot-002")
                unack = sender.deliver(req2, lambda r: send_over_loopback(url, r))
                assert unack.status == "unacknowledged"
                assert unack.acknowledged is False
                assert "503" in (unack.error or "")
                assert len(dlq.list_dead()) == 1
            finally:
                s_bus.close()
    finally:
        stop_ev.set()
        proc.join(timeout=10.0)
        assert proc.exitcode == 0


def test_fail_closed_contract_validation() -> None:
    with pytest.raises(DeliveryContractError, match="differ"):
        _sample_request(target_node="nvidia")
    with pytest.raises(DeliveryContractError, match="non-empty"):
        _sample_request(correlation_id="   ")
    with pytest.raises(DeliveryContractError, match="forbidden secret"):
        _sample_request(arguments={"api_key": "secret"})
    with pytest.raises(DeliveryContractError, match="acknowledged=False"):
        DeliveryAck(
            ack_id="",
            request_id="r",
            correlation_id="c",
            idempotency_key="i",
            target_node="heyasa-mini-pc",
            status="unacknowledged",
            acknowledged=True,
            execution_count=0,
            response_digest="",
        )
    with pytest.raises(ValueError, match="non-loopback"):
        send_over_loopback("http://192.168.188.69:18799/pilot-2n/deliver", _sample_request())
