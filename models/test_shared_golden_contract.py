"""Shared golden contract validation for URIBus record building (INT-003)."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from uribus.record_builder import (
    DEFAULT_STATUS_BY_KIND,
    DSL_KIND_PREFIXES,
    build_record,
)
from uribus.records import LEGACY_RECORD_SCHEMA
from uribus.uri import parse_uri_parts

FIXTURE = Path(__file__).resolve().parent / "golden-contract-v1.json"
FIXTURE_SHA256 = "3b6ae8bb8aa371eb13f9585c43ea53f0dbdf1bdfe5c40917cb71243155b588bd"


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_fixture_is_versioned_and_matches_shared_digest():
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA256
    fixture = _fixture()
    assert fixture["schema"] == "uritime.golden-contract/v1"
    assert fixture["schema_version"] == 1
    assert fixture["dsl_prefixes"] == {"log": "LOG", "intent": "PLAN"}
    for kind, prefix in fixture["dsl_prefixes"].items():
        assert DSL_KIND_PREFIXES[kind] == prefix
    for kind, values in fixture["statuses"].items():
        assert values and len(values) == len(set(values))
        assert DEFAULT_STATUS_BY_KIND[kind] in values
    codes = [item["code"] for item in fixture["errors"]]
    assert codes and len(codes) == len(set(codes))
    assert all(re.fullmatch(r"[a-z][a-z0-9_]+", code) for code in codes)
    assert {item["type"] for item in fixture["errors"]} <= {"URTError", "RecordError"}


def test_record_builder_roundtrips_golden_log_and_plan_records():
    fixture = _fixture()
    identifiers = fixture["identifiers"]
    uri_parts = parse_uri_parts(identifiers["uri"])
    assert uri_parts["raw"] == identifiers["uri"]
    assert identifiers["urt"].startswith("urt:v1:instant:")
    assert identifiers["urn"].startswith("urn:uuid:")
    for record in fixture["records"]:
        match = re.search(r"URT\(at=([^,)]+)", record["dsl"])
        assert match is not None
        at = int(
            datetime.fromisoformat(match.group(1).replace("Z", "+00:00"))
            .astimezone(timezone.utc)
            .timestamp()
            * 1_000_000
        )
        inputs = (identifiers["urn"],) if "URN_IN(urn:" in record["dsl"] else ()
        rebuilt = build_record(
            kind=record["kind"],
            uri=identifiers["uri"],
            status=record["status"],
            at_us=at,
            inputs=inputs,
            schema=LEGACY_RECORD_SCHEMA,
        )
        assert rebuilt["schema"] == LEGACY_RECORD_SCHEMA
        assert rebuilt["kind"] == record["kind"]
        assert rebuilt["status"] == record["status"]
        assert rebuilt["dsl"] == record["dsl"]
        assert rebuilt["urt"]["urt_uri"] == f"urt:v1:instant:{match.group(1)}"
