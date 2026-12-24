"""Tests for enterprise/IO event normalization, secret blocking, and replay guard (UB-03)."""
from __future__ import annotations

import pytest

from uribus.enterprise_events import EventReplayGuard, SUPPORTED_CHANNELS, normalize_enterprise_event


def _event(channel: str, idx: int = 1) -> dict:
    return {
        "event_id": f"evt-{channel}-{idx}",
        "channel": channel,
        "source": f"adapter:{channel}",
        "uri": f"proc://uribus/{channel}/ingest/v1",
        "urn": f"urn:uribus:{channel}:item:{idx}",
        "urt": "urt:v1:instant:2026-12-24T09:00:00Z",
        "scope": "tenant:acme",
        "metadata": {"ok": True},
    }


def test_all_seven_channels_normalize_and_replay_does_not_duplicate() -> None:
    guard = EventReplayGuard()
    assert len(SUPPORTED_CHANNELS) == 7
    for ch in sorted(SUPPORTED_CHANNELS):
        first, replayed1 = guard.accept(_event(ch))
        second, replayed2 = guard.accept(_event(ch))
        assert replayed1 is False
        assert replayed2 is True
        assert first == second
        assert first["secrets_checked"] is True


@pytest.mark.parametrize(
    "bad",
    [
        {"token": "secret"},
        {"metadata": {"authorization": "Bearer abc"}},
        {"metadata": {"url": "https://example.test/api?sig=synthetic-placeholder"}},
        {"channel": "pigeon"},
        {"urn": "not-a-urn"},
        {"urt": "2026-12-24T09:00:00Z"},
    ],
)
def test_secret_leak_and_malformed_identities_rejected(bad: dict) -> None:
    ev = _event("mqtt")
    ev.update(bad)
    with pytest.raises(ValueError):
        normalize_enterprise_event(ev)
