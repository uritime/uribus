"""Reusable deterministic transport contract checker for URIBus (BUS-012).

The checker exercises only the public pub/sub + request/reply surface so the
in-process default and future optional transports can share one conformance
contract without importing transport internals.
"""
from __future__ import annotations

from typing import Any, Callable

SCHEMA = "uritime.uribus.transport-contract/v1"


class TransportContractError(ValueError):
    """Raised when a transport violates the URIBus transport contract."""


def _run_check(name: str, fn: Callable[[], Any]) -> dict[str, Any]:
    try:
        detail = fn()
        return {"name": name, "passed": True, "detail": detail}
    except Exception as exc:  # noqa: BLE001 - contract isolates each check
        return {"name": name, "passed": False, "detail": f"{type(exc).__name__}: {exc}"}


def check_transport_contract(transport: Any) -> dict[str, Any]:
    """Run deterministic contract checks and return a structured report."""
    checks: list[dict[str, Any]] = []

    def require_methods() -> str:
        for name in ("subscribe", "publish", "request", "on_reconnect", "notify_reconnected"):
            if not callable(getattr(transport, name, None)):
                raise AssertionError(f"transport is missing callable {name}()")
        return "required methods present"

    checks.append(_run_check("methods", require_methods))

    def exact_publish_and_unsubscribe() -> str:
        received: list[Any] = []
        unsubscribe = transport.subscribe("contract.exact", lambda subject, message: received.append((subject, message)))
        delivered = transport.publish("contract.exact", {"value": 1})
        assert delivered == 1, f"expected one delivery, got {delivered}"
        assert received == [("contract.exact", {"value": 1})], f"unexpected deliveries: {received!r}"
        unsubscribe()
        assert transport.publish("contract.exact", {"value": 2}) == 0, "unsubscribe did not remove handler"
        assert len(received) == 1, "handler called after unsubscribe"
        return "exact delivery and unsubscribe"

    checks.append(_run_check("exact_publish_and_unsubscribe", exact_publish_and_unsubscribe))

    def wildcard_subjects() -> str:
        received: list[str] = []
        unsubscribe_gt = transport.subscribe("contract.>", lambda subject, _message: received.append(subject))
        unsubscribe_star = transport.subscribe("contract.*.leaf", lambda subject, _message: received.append(subject))
        try:
            assert transport.publish("contract.a.b", {"n": 1}) == 1
            assert transport.publish("contract.x.leaf", {"n": 2}) == 2
            assert received == ["contract.a.b", "contract.x.leaf", "contract.x.leaf"], f"unexpected wildcard deliveries: {received!r}"
        finally:
            unsubscribe_gt()
            unsubscribe_star()
        return "> and * wildcard matching"

    checks.append(_run_check("wildcard_subjects", wildcard_subjects))

    def queue_group_single_delivery() -> str:
        received: list[tuple[int, int]] = []
        unsub_a = transport.subscribe(
            "contract.queue.job",
            lambda _subject, message: received.append((0, message["n"])),
            queue="workers",
        )
        unsub_b = transport.subscribe(
            "contract.queue.job",
            lambda _subject, message: received.append((1, message["n"])),
            queue="workers",
        )
        try:
            first = transport.publish("contract.queue.job", {"n": 1})
            second = transport.publish("contract.queue.job", {"n": 2})
            assert first == 1 and second == 1, "queue group must deliver each message once"
            assert sorted(value for _worker, value in received) == [1, 2]
        finally:
            unsub_a()
            unsub_b()
        return "queue group delivered each message once"

    checks.append(_run_check("queue_group_single_delivery", queue_group_single_delivery))

    def request_reply_and_no_responder() -> str:
        unsub = transport.subscribe(
            "contract.request.echo",
            lambda subject, message: {"ok": subject, "value": message.get("value", 0) + 1},
        )
        try:
            reply = transport.request("contract.request.echo", {"value": 6})
            assert reply == {"ok": "contract.request.echo", "value": 7}, f"unexpected reply: {reply!r}"
        finally:
            unsub()
        raised = False
        try:
            transport.request("contract.request.missing", {})
        except Exception:
            raised = True
        assert raised, "request without responder must fail"
        return "request/reply and no-responder failure"

    checks.append(_run_check("request_reply_and_no_responder", request_reply_and_no_responder))

    def cloud_export_denial() -> str:
        if not hasattr(transport, "deny_cloud_exports"):
            raise AssertionError("transport is missing deny_cloud_exports attribute")
        cloud: list[Any] = []
        local: list[Any] = []
        unsub_cloud = transport.subscribe(
            "urtl.contract.test",
            lambda subject, message: cloud.append((subject, message)),
            subscriber_site="cloud",
        )
        unsub_local = transport.subscribe(
            "urtl.contract.test",
            lambda subject, message: local.append((subject, message)),
            subscriber_site="local",
        )
        try:
            delivered = transport.publish("urtl.contract.test", {"n": 1})
            assert delivered == 1, f"expected only local delivery, got {delivered}"
            assert cloud == [], "cloud subscriber received denied export subject"
            assert len(local) == 1, "local subscriber did not receive message"
        finally:
            unsub_cloud()
            unsub_local()
        return "cloud export denial preserved"

    checks.append(_run_check("cloud_export_denial", cloud_export_denial))

    def reconnect_callback() -> str:
        calls: list[bool] = []
        transport.on_reconnect(lambda: calls.append(True))
        notified = transport.notify_reconnected()
        assert notified >= 1, f"expected at least one reconnect callback, got {notified}"
        assert calls == [True], f"reconnect callback not invoked: {calls!r}"
        return "reconnect callback invoked"

    checks.append(_run_check("reconnect_callback", reconnect_callback))
    return {
        "schema": SCHEMA,
        "transport": type(transport).__name__,
        "ok": all(check["passed"] for check in checks),
        "checks": checks,
    }


def assert_transport_contract(transport: Any) -> dict[str, Any]:
    report = check_transport_contract(transport)
    if not report["ok"]:
        failed = [check["name"] for check in report["checks"] if not check["passed"]]
        raise TransportContractError(f"transport contract failed: {', '.join(failed)}")
    return report


__all__ = [
    "SCHEMA",
    "TransportContractError",
    "assert_transport_contract",
    "check_transport_contract",
]
