from __future__ import annotations

import argparse

import pytest

from uribus.cli_common import add_query_arguments, normalize_dash_values, query_options_from_args
from uribus.record_builder import build_record, normalize_ref
from uribus.records import LEGACY_RECORD_SCHEMA, URIBUS_RECORD_SCHEMA, record_repo, record_ticket
from uribus.time import format_us, now_us, parse_time_us, time_path
from uribus.uri import clean_segment, parse_uri_parts


def test_time_helpers_roundtrip_and_sugar():
    assert format_us(0) == "1970-01-01T00:00:00Z"
    assert format_us(1_700_000_000_123_456).startswith("2023-11-14T22:13:20.123456")
    assert time_path(1_700_000_000_123_456) == "t/2023/11/14/22/13/20.123456"
    now = 1_700_100_000_000_000
    assert parse_time_us("now() - interval 2 hour", now=now) == now - 2 * 3_600_000_000
    assert abs(parse_time_us("now()") - now_us()) < 5_000_000


def test_uri_and_segment_normalization():
    parsed = parse_uri_parts("proc://Example/Step One/Run?x=1&y=2")
    assert parsed["scheme"] == "proc"
    assert parsed["service"] == "example"
    assert parsed["process"] == "Step One"
    assert parsed["action"] == "Run"
    assert parsed["params"] == {"x": "1", "y": "2"}
    assert parsed["op_path"] == "op/proc/example/step-one/run"
    assert parse_uri_parts("cmd://host#frag")["action"] == "frag"
    assert clean_segment("  A/B C  ") == "a-b-c"


def test_record_builder_is_deterministic_and_schema_switchable():
    options = dict(
        kind="log",
        uri="proc://svc/process/action",
        status="succeeded",
        summary="done",
        source="test",
        inputs=["urn:test:in"],
        outputs=[{"urn": "urn:test:out", "role": "primary"}],
        run_id="run-1",
        causation_id="evt-root",
        metadata={"step_id": "s1"},
        actor="tester",
        at_us=1_700_000_000_000_000,
    )
    first = build_record(**options)
    second = build_record(**options)
    assert first["schema"] == URIBUS_RECORD_SCHEMA
    assert first["event_id"] == second["event_id"]
    assert first["event_id"].startswith("evt-")
    assert first["inputs"][0]["urn"] == "urn:test:in"
    assert first["outputs"][0]["urn"] == "urn:test:out"
    assert first["urt"]["time_path"] == "t/2023/11/14/22/13/20.000000"
    assert "PLAN" not in first["dsl"]
    assert build_record(**{**options, "kind": "plan"})["kind"] == "intent"
    assert build_record(**{**options, "kind": "flow"})["kind"] == "template"
    legacy = build_record(**{**options, "schema": LEGACY_RECORD_SCHEMA})
    assert legacy["schema"] == LEGACY_RECORD_SCHEMA


def test_record_builder_redaction_hook():
    record = build_record(
        kind="log",
        uri="proc://svc/action",
        source="test",
        summary="sensitive value",
        metadata={"note": "sensitive value"},
        at_us=1_700_000_000_000_000,
        redact=lambda value: value.replace("sensitive value", "[redacted]"),
    )
    assert record["summary"] == "[redacted]"
    assert record["metadata"]["note"] == "[redacted]"


def test_record_aliases_and_cli_common():
    record = {"metadata": {"ticket_id": "ticket-7"}, "repository": "owner/repo"}
    assert record_ticket(record) == "ticket-7"
    assert record_repo(record) == "owner/repo"
    assert normalize_ref("urn:test:x", planned=True) == {
        "urn": "urn:test:x", "role": "primary", "digest": None, "sensitivity": "internal", "planned": True,
    }
    parser = argparse.ArgumentParser()
    add_query_arguments(parser)
    args = parser.parse_args(normalize_dash_values(["select *", "--kind", "log", "--json", "--sort", "-urt_at", "--limit", "2"]))
    options = query_options_from_args(args)
    assert options["kind"] == ["log"]
    assert options["sort"] == "-urt_at"
    assert options["limit"] == 2
    assert args.format == "json"


def test_record_builder_contract_kind_is_transparent_and_inert():
    digest = "sha256:" + "a" * 64
    record = build_record(
        kind="contract",
        uri="contract://wellmanifest/demo/v1",
        status="active",
        metadata={"contract": {
            "id": "demo",
            "digest": digest,
            "parties": ["human:tom", "bot:validator"],
            "terms": ["urn:uritime:contract:demo-terms"],
            "effective": "2026-12-13T00:00:00Z",
            "expires": "2026-12-14T00:00:00Z",
        }},
        at_us=1_700_000_000_000_000,
    )
    assert record["kind"] == "contract"
    assert record["status"] == "active"
    assert record["stage"] == "ratified"
    assert record["log_type"] == "contract"
    assert record["summary"] == "CONTRACT demo"
    assert "CONTRACT(id=demo" in record["dsl"]
    assert "parties=human:tom|bot:validator" in record["dsl"]


def test_record_builder_contract_rejects_missing_or_invalid_metadata():
    with pytest.raises(ValueError, match="metadata\\['contract'\\]"):
        build_record(kind="contract", uri="contract://wellmanifest/demo/v1")
    with pytest.raises(ValueError, match="sha256 digest"):
        build_record(
            kind="contract",
            uri="contract://wellmanifest/demo/v1",
            metadata={"contract": {"id": "demo", "digest": "bad", "parties": ["human:tom"]}},
        )
    with pytest.raises(ValueError, match="at least one party"):
        build_record(
            kind="contract",
            uri="contract://wellmanifest/demo/v1",
            metadata={"contract": {"id": "demo", "digest": "sha256:" + "a" * 64, "parties": []}},
        )
