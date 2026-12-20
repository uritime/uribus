"""BUS-012 transport contract checker regression tests."""
from __future__ import annotations

from uribus.transport_contract import (
    SCHEMA,
    TransportContractError,
    assert_transport_contract,
    check_transport_contract,
)
from urtlog import InMemoryUriTransport


class _BrokenTransport:
    def subscribe(self, pattern, handler, *, queue=None, subscriber_site="local"):
        return lambda: None

    def publish(self, subject, message):
        return 0

    def request(self, subject, message):
        raise NotImplementedError("no responders")

    def on_reconnect(self, callback):
        return None

    def notify_reconnected(self):
        return 0


def test_in_memory_transport_satisfies_contract():
    report = assert_transport_contract(InMemoryUriTransport())
    assert report["schema"] == SCHEMA
    assert report["transport"] == "InMemoryUriTransport"
    assert report["ok"] is True
    assert all(check["passed"] for check in report["checks"])
    assert [check["name"] for check in report["checks"]] == [
        "methods",
        "exact_publish_and_unsubscribe",
        "wildcard_subjects",
        "queue_group_single_delivery",
        "request_reply_and_no_responder",
        "cloud_export_denial",
        "reconnect_callback",
    ]


def test_broken_transport_fails_deterministically():
    report = check_transport_contract(_BrokenTransport())
    assert report["ok"] is False
    failed = [check["name"] for check in report["checks"] if not check["passed"]]
    assert failed == [
        "exact_publish_and_unsubscribe",
        "wildcard_subjects",
        "queue_group_single_delivery",
        "request_reply_and_no_responder",
        "cloud_export_denial",
        "reconnect_callback",
    ]
    try:
        assert_transport_contract(_BrokenTransport())
    except TransportContractError as exc:
        assert "transport contract failed" in str(exc)
    else:
        raise AssertionError("broken transport was accepted")
