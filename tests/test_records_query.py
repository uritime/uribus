from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from uribus.records import (
    LEGACY_RECORD_SCHEMA,
    URIBUS_RECORD_SCHEMA,
    RecordError,
    filter_records,
    group_by_run,
    iter_jsonl,
    normalize_record,
    read_jsonl,
    read_records,
    record_index,
    to_uribus_record,
    write_jsonl,
)
from uribus.query import (
    QueryError,
    format_rows,
    parse_query,
    query_paths,
    run_query,
)


def record(event_id: str, at_us: int, *, kind="log", status="succeeded", run_id="run-1", ticket="ticket-7", extra=None, schema=LEGACY_RECORD_SCHEMA):
    payload = {
        "schema": schema,
        "event_id": event_id,
        "kind": kind,
        "source": "test",
        "urt": {"at": f"2026-12-12T00:00:00.{at_us % 1_000_000:06d}Z", "at_us": at_us},
        "uri": {"raw": f"proc://test/{event_id}"},
        "status": status,
        "stage": "completed",
        "run_id": run_id,
        "parent_run_id": None,
        "causation_id": "evt-root" if event_id != "evt-root" else None,
        "summary": f"summary {event_id}",
        "metadata": {"ticket": ticket, "step_id": "step-1"},
    }
    if extra:
        payload.update(extra)
    return payload


def test_normalize_accepts_v2_and_v1_and_keeps_fields():
    legacy = record("evt-a", 1_700_000_000_000_000)
    assert normalize_record(legacy)["schema"] == LEGACY_RECORD_SCHEMA
    promoted = to_uribus_record(legacy)
    assert promoted["schema"] == URIBUS_RECORD_SCHEMA
    assert promoted["event_id"] == "evt-a"
    assert promoted["ticket"] == "ticket-7"
    assert promoted["urt_at"].startswith("2023-11-14")


def test_write_read_index_and_group(tmp_path: Path):
    path = tmp_path / "records.uribus.jsonl"
    written = write_jsonl(path, [record("evt-root", 1_700_000_000_000_000), record("evt-b", 1_700_000_001_000_000)], append=False)
    assert written == 2
    rows = read_jsonl(path)
    assert [row["schema"] for row in rows] == [URIBUS_RECORD_SCHEMA, URIBUS_RECORD_SCHEMA]
    index = record_index(rows)
    assert index["by_run"]["run-1"] == [row["event_id"] for row in rows]
    assert index["by_causation"]["evt-root"] == ["evt-b"]
    grouped = group_by_run(rows)
    assert list(grouped) == ["run-1"] and len(grouped["run-1"]) == 2


def test_filters(tmp_path: Path):
    rows = [
        record("evt-1", 1_700_000_000_000_000, kind="intent", status="planned"),
        record("evt-2", 1_700_000_100_000_000, kind="log", status="failed"),
    ]
    assert [r["event_id"] for r in filter_records(rows, kind="intent")] == ["evt-1"]
    assert [r["event_id"] for r in filter_records(rows, status="failed", text="evt-2")] == ["evt-2"]
    assert [r["event_id"] for r in filter_records(rows, since=1_700_000_050_000_000)] == ["evt-2"]
    assert [r["event_id"] for r in filter_records(rows, until=1_700_000_050_000_000)] == ["evt-1"]


def test_parse_and_group_query():
    plan = parse_query("select kind, count(*) as n from records group by kind order by n desc limit 3")
    assert plan.limit == 3
    assert plan.group_by == ("kind",)
    rows = [
        record("evt-1", 1_700_000_000_000_000, kind="intent"),
        record("evt-2", 1_700_000_100_000_000, kind="log"),
        record("evt-3", 1_700_000_200_000_000, kind="log"),
    ]
    result = run_query(rows, plan=plan)
    assert result.rows == [{"kind": "log", "n": 2}, {"kind": "intent", "n": 1}]


def test_where_operators_and_time_sugar():
    now = 1_700_100_000_000_000
    rows = [
        record("evt-old", now - 3 * 86_400_000_000, status="failed", ticket="ticket-1"),
        record("evt-new", now - 3_600_000_000, status="succeeded", ticket="ticket-2"),
        record("evt-mid", now - 2 * 86_400_000_000, status="failed", ticket="ticket-2"),
    ]
    sql = (
        "select event_id from records where status = 'failed' "
        "and ticket in ('ticket-1','ticket-2') "
        "and not uri like '%nope%' "
        "and urt_at >= now() - interval 1 day"
    )
    result = run_query(rows, sql, now=now)
    # All failures in range are older than one day, so the status filter must stay strict.
    assert result.rows == []
    recent = run_query(rows, "select event_id from records where urt_at >= now() - interval 1 day", now=now)
    assert [row["event_id"] for row in recent.rows] == ["evt-new"]


def test_since_until_sugar_and_sort_override():
    now = 1_700_100_000_000_000
    rows = [
        record("evt-old", now - 3 * 86_400_000_000),
        record("evt-new", now - 3_600_000_000),
    ]
    result = run_query(rows, "select event_id from records since now() - interval 2 day until now()", now=now)
    assert [row["event_id"] for row in result.rows] == ["evt-new"]
    result = run_query(rows, "select event_id from records", sort="-urt_at", limit=1)
    assert [row["event_id"] for row in result.rows] == ["evt-new"]


def test_is_null_and_is_not_null():
    rows = [record("evt-1", 1_700_000_000_000_000, run_id="run-1"), record("evt-2", 1_700_000_100_000_000, run_id=None)]
    result = run_query(rows, "select event_id from records where run_id is null")
    assert [row["event_id"] for row in result.rows] == ["evt-2"]
    result = run_query(rows, "select event_id from records where run_id is not null")
    assert [row["event_id"] for row in result.rows] == ["evt-1"]


def test_dotted_metadata_and_star_projection():
    rows = [record("evt-1", 1_700_000_000_000_000)]
    result = run_query(rows, "select event_id, metadata.step_id from records")
    assert result.rows == [{"event_id": "evt-1", "metadata.step_id": "step-1"}]
    star = run_query(rows, "select * from records where ticket = 'ticket-7'")
    assert star.rows[0]["event_id"] == "evt-1"
    assert star.rows[0]["ticket"] == "ticket-7"


def test_query_paths_and_formats(tmp_path: Path):
    path = tmp_path / "run.uribus.jsonl"
    write_jsonl(path, [record("evt-1", 1_700_000_000_000_000, status="failed")], append=False)
    result = query_paths([path], "select event_id, status from records")
    assert result.rows == [{"event_id": "evt-1", "status": "failed"}]
    assert "event_id" in format_rows(result.rows, "table")
    assert json.loads(format_rows(result.rows, "json"))[0]["event_id"] == "evt-1"
    jsonl = format_rows(result.rows, "jsonl").splitlines()
    assert json.loads(jsonl[0])["status"] == "failed"
    assert format_rows(result.rows, "csv").splitlines() == ["event_id,status", "evt-1,failed"]


def test_engine_seam_and_bad_sql():
    with pytest.raises(QueryError):
        run_query([], "select from", engine="duckdb")
    with pytest.raises(QueryError):
        parse_query("select from records where")


def test_jsonl_readers_support_optional_parse_float_decimal(tmp_path: Path):
    base = record("evt-dec", 1_700_000_000_000_000)
    base["metadata"] = {"step_id": "step-1", "result": {"a": "__A__", "b": "__B__", "c": "__C__", "d": "__D__"}}
    raw_line = (
        json.dumps(base)
        .replace('"__A__"', "9007199254740993.0")
        .replace('"__B__"', "1.0000000000000001")
        .replace('"__C__"', "1e-400")
        .replace('"__D__"', "10e-401")
    )
    path = tmp_path / "decimal.jsonl"
    path.write_text(raw_line + "\n", encoding="utf-8")

    # Default behavior stays float (backwards-compatible).
    default_rows = read_jsonl(path)
    assert type(default_rows[0]["metadata"]["result"]["a"]) is float

    for rows in (
        list(iter_jsonl(path, strict=True, parse_float=Decimal)),
        read_jsonl(path, strict=True, parse_float=Decimal),
        read_records([path], strict=True, parse_float=Decimal),
    ):
        result = rows[0]["metadata"]["result"]
        assert type(result["a"]) is Decimal
        assert result["a"] == Decimal(9007199254740993)
        assert result["a"] != Decimal(9007199254740992)
        assert result["b"] != Decimal(1)
        assert result["c"] != Decimal(0)
        assert result["c"] == result["d"]

    bad_json = tmp_path / "bad.jsonl"
    bad_json.write_text("{not-json\n", encoding="utf-8")
    with pytest.raises(RecordError):
        read_jsonl(bad_json, strict=True, parse_float=Decimal)

    bad_env = tmp_path / "bad-env.jsonl"
    bad_env.write_text('{"schema": "unknown.v0", "value": 1.5}\n', encoding="utf-8")
    with pytest.raises(RecordError):
        read_jsonl(bad_env, strict=True, parse_float=Decimal)
