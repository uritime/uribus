"""Tests for tolerant scope_uri/event_type upcasting and continuous stream fluctuation audit."""
from __future__ import annotations

import json
import time
from pathlib import Path

from uribus.cli import main as cli_main
from uribus.fluctuations import analyze_stream_fluctuations
from uribus.records import URIBUS_RECORD_SCHEMA, normalize_record, upcast_record


def test_upcast_record_tolerant_foreign_and_strict_v1() -> None:
    foreign = {
        "schema": "jira.export/v0",
        "ext_key": "FOR-7",
        "repository": "acme/foreign-app",
        "status": "wontfix",
        "api_body": {"event_type": "ticket.sync", "custom_tag": "blue"},
    }
    up = upcast_record(
        foreign,
        field_aliases={"ext_key": "ticket"},
        state_aliases={"wontfix": "canceled"},
    )
    assert up["ticket"] == "FOR-7"
    assert up["scope_uri"] == "scope://github/acme/foreign-app"
    assert up["event_type"] == "ticket.sync"
    assert up["canonical_state"] == "canceled"
    assert up["preserved_extensions"]["custom_tag"] == "blue"
    assert "ext:custom_tag" in up["drift_fields"]

    # Existing strict normalize_record remains backward-compatible for uribus v1
    v1 = normalize_record({"schema": URIBUS_RECORD_SCHEMA, "event_id": "e1", "kind": "log", "status": "succeeded"}, strict=True)
    assert v1["event_id"] == "e1"


def test_analyze_stream_fluctuations_and_cli_audit(tmp_path: Path, capsys: object) -> None:
    now_us = int(time.time() * 1_000_000)
    recs = []
    for i in range(40):
        recs.append(
            {
                "schema": URIBUS_RECORD_SCHEMA,
                "event_id": f"b-{i}",
                "kind": "log",
                "log_type": "ticket.eval",
                "at_us": now_us - (3 + i % 12) * 3600 * 1_000_000,
                "repository": "acme/foreign-app",
                "uri": "proc://acme/eval",
                "status": "succeeded",
            }
        )
    for i in range(10):
        recs.append(
            {
                "schema": "custom.foreign/v0",
                "event_id": f"s-{i}",
                "kind": "log",
                "log_type": "ticket.eval",
                "at_us": now_us - (i + 1) * 60 * 1_000_000,
                "repository": "acme/foreign-app",
                "uri": "proc://acme/storm",
                "status": "failed" if i < 6 else "succeeded",
                "foreign_extra": "drift",
            }
        )

    stream_file = tmp_path / "events.jsonl"
    stream_file.write_text("\n".join(json.dumps(r) for r in recs) + "\n", encoding="utf-8")

    rc = cli_main(["audit", "--path", str(stream_file), "--scope", "scope://github/acme/foreign-app", "--event-type", "ticket.eval", "--min-samples", "3", "--format", "json"])
    assert rc == 0
    captured = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    codes = {a["code"] for a in captured["anomalies"]}
    assert "ERROR_RATE_SPIKE" in codes
    assert "TRAFFIC_STORM_SURGE" in codes
    assert "SCHEMA_DRIFT_CLUSTERING" in codes
    assert captured["advisory_only"] is True
    assert captured["grants_authority"] is False

    # Unfiltered helper check
    res = analyze_stream_fluctuations(recs, scope_prefix="scope://github/other", now_us=now_us)
    assert res["records_matched"] == 0
