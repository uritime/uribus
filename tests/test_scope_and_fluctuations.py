"""Tests for tolerant scope_uri/event_type upcasting and continuous stream fluctuation audit."""
from __future__ import annotations

import json
import time
from pathlib import Path

from uribus.cli import main as cli_main
from uribus.fluctuations import analyze_stream_fluctuations
from uribus.live_client import validate_loopback_api_url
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


def test_fluctuations_cluster_and_concentration_parity() -> None:
    now_us = int(time.time() * 1_000_000)
    recs: list[dict[str, object]] = []
    # 520 short-window events: 185 on proc://h/reg (35.58%, < 50% storm_share),
    # 26 failing on proc://h/eval (cluster >= 25), 309 healthy across 3 URIs -> diluted error rate
    for i in range(185):
        recs.append({"schema": URIBUS_RECORD_SCHEMA, "event_id": f"c-{i}", "kind": "log", "at_us": now_us - (i % 50 + 1) * 60_000_000, "uri": "proc://h/reg", "status": "succeeded"})
    for i in range(26):
        recs.append({"schema": URIBUS_RECORD_SCHEMA, "event_id": f"f-{i}", "kind": "log", "at_us": now_us - (i % 40 + 1) * 60_000_000, "uri": "proc://h/eval", "status": "failed"})
    for i in range(309):
        recs.append({"schema": URIBUS_RECORD_SCHEMA, "event_id": f"ok-{i}", "kind": "log", "at_us": now_us - (i % 55 + 1) * 60_000_000, "uri": f"proc://h/w{i % 3}", "status": "succeeded"})
    for i in range(10):
        recs.append({"schema": URIBUS_RECORD_SCHEMA, "event_id": f"old-{i}", "kind": "log", "at_us": now_us - (4 + i) * 3600_000_000, "uri": "proc://h/eval", "status": "failed"})

    report = analyze_stream_fluctuations(recs, now_us=now_us)
    by_code = {a["code"]: a for a in report["anomalies"]}
    assert "TRAFFIC_STORM_SURGE" not in by_code
    assert "ERROR_RATE_SPIKE" not in by_code
    assert by_code["ELEVATED_URI_CONCENTRATION"]["uri"] == "proc://h/reg"
    assert by_code["ELEVATED_URI_CONCENTRATION"]["share"] >= 0.30
    assert by_code["PERSISTENT_URI_FAILURE_CLUSTER"] == {
        "code": "PERSISTENT_URI_FAILURE_CLUSTER",
        "uri": "proc://h/eval",
        "short_count": 26,
        "long_count": 36,
    }


def test_validate_loopback_api_url_and_cli_call_scope(capsys: object) -> None:
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import pytest

    assert validate_loopback_api_url("http://127.0.0.1:18799") == "http://127.0.0.1:18799"
    assert validate_loopback_api_url("http://localhost:18799/") == "http://127.0.0.1:18799"
    assert validate_loopback_api_url("http://[::1]:18799") == "http://[::1]:18799"
    for bad in ("https://example.com", "http://10.0.0.1:18799", "http://0.0.0.0:18799"):
        with pytest.raises(ValueError):
            validate_loopback_api_url(bad)

    seen: list[dict[str, object]] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            reply = json.dumps({"ok": True, "result": {"echo_uri": body["uri"], "arguments": body["arguments"]}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *_args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{srv.server_port}"
        assert cli_main(["call", "proc://uribus/system/ping", "--arg-json", '{"probe":true}', "--api-url", url]) == 0
        out1 = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
        assert out1["result"]["echo_uri"] == "proc://uribus/system/ping"
        assert cli_main(["scope", "get", "scope://github/wellmanifest/uribus", "--api-url", url]) == 0
        out2 = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
        assert out2["result"]["echo_uri"] == "proc://uribus/scope/standards/get"
        assert out2["result"]["arguments"]["scope_uri"] == "scope://github/wellmanifest/uribus"
    finally:
        srv.shutdown()
        srv.server_close()
