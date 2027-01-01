"""Use exact UTC observations as the reference for UriBus replay."""

from datetime import datetime, timedelta, timezone
import json

import pytest

from uribus.record_builder import build_record
from uribus.records import read_records, record_time_us
from uribus.time import TimeValueError, format_us, parse_time_us, time_path


@pytest.mark.parametrize(
    "us",
    [0, 249, -249, 999_999, -1, 1_000_001, -1_000_001, 2**53 - 1, -(2**53 - 1)],
)
def test_text_and_datetime_match_exact_epoch(us):
    dt = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=us)
    assert parse_time_us(dt) == parse_time_us(dt.replace(tzinfo=None)) == us
    assert parse_time_us(format_us(us)) == us
    assert time_path(us) == dt.strftime("t/%Y/%m/%d/%H/%M/%S.%f")
    assert record_time_us({"urt": {"at": format_us(us)}}) == us


def test_offset_interval_and_existing_syntax():
    assert parse_time_us("1970-01-01T01:00:00.000249+01:00") == 249
    assert parse_time_us("1970-01-01T00:00:00.000249") == 249
    assert parse_time_us("now() - interval 1 second", now=249) == -999_751
    assert format_us(100_000) == "1970-01-01T00:00:00.1Z"
    assert format_us(1.75) == "1970-01-01T00:00:00.000002Z"
    assert format_us(None) is None
    with pytest.raises(TimeValueError):
        parse_time_us(False)


def test_record_at_boundary_does_not_move_to_another_time_key(tmp_path):
    us = 2**53 - 1
    record = build_record(kind="sensor", uri="proc://serviceradar/catalog/query/service", at_us=us)
    path = tmp_path / "events.jsonl"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    (observed,) = read_records([path])
    assert record_time_us(observed) == parse_time_us(observed["urt"]["at"]) == us
    assert observed["urt"]["time_path"] == time_path(us)
    assert observed["urt"]["at"] in observed["dsl"]
