"""BUS-013 query interface parity regression tests."""
from __future__ import annotations

from pathlib import Path

import pytest

from uribus.interface_parity import SCHEMA, check_query_parity
from uribus.records import URIBUS_RECORD_SCHEMA, write_jsonl


def _fixture(tmp_path: Path) -> Path:
    path = tmp_path / "records.uribus.jsonl"
    records = [
        {
            "schema": URIBUS_RECORD_SCHEMA,
            "event_id": "evt-1",
            "kind": "intent",
            "source": "test",
            "urt": {"at_us": 1_700_000_000_000_000, "at": "2023-11-14T22:13:20Z"},
            "uri": {"raw": "proc://test/evt-1"},
            "status": "planned",
            "run_id": "run-1",
        },
        {
            "schema": URIBUS_RECORD_SCHEMA,
            "event_id": "evt-2",
            "kind": "log",
            "source": "test",
            "urt": {"at_us": 1_700_000_001_000_000, "at": "2023-11-14T22:13:21Z"},
            "uri": {"raw": "proc://test/evt-2"},
            "status": "failed",
            "run_id": "run-1",
        },
        {
            "schema": URIBUS_RECORD_SCHEMA,
            "event_id": "evt-3",
            "kind": "log",
            "source": "test",
            "urt": {"at_us": 1_700_000_002_000_000, "at": "2023-11-14T22:13:22Z"},
            "uri": {"raw": "proc://test/evt-3"},
            "status": "succeeded",
            "run_id": "run-2",
        },
    ]
    write_jsonl(path, records, append=False)
    return path


def test_python_cli_and_apifit_query_parity(tmp_path: Path):
    path = _fixture(tmp_path)
    first = check_query_parity([path], "select event_id, status from records order by event_id")
    assert first["schema"] == SCHEMA
    assert first["ok"] is True and first["differences"] == []
    assert first["surfaces"]["python"]["rows"] == [
        {"event_id": "evt-1", "status": "planned"},
        {"event_id": "evt-2", "status": "failed"},
        {"event_id": "evt-3", "status": "succeeded"},
    ]
    assert first["surfaces"]["cli"]["ok"] is True
    assert first["surfaces"]["apifit"]["available"] in (True, False)
    if first["surfaces"]["apifit"]["available"]:
        assert first["surfaces"]["apifit"]["rows"] == first["surfaces"]["python"]["rows"]
    second = check_query_parity([path], "select event_id, status from records order by event_id")
    assert second == first


def test_query_parity_with_options_and_error_fail_closed(tmp_path: Path):
    path = _fixture(tmp_path)
    limited = check_query_parity(
        [path],
        "select event_id from records order by event_id",
        options={"limit": 1, "kind": ["log"], "status": "failed"},
    )
    assert limited["ok"] is True
    assert limited["surfaces"]["python"]["rows"] == [{"event_id": "evt-2"}]
    assert limited["surfaces"]["cli"]["rows"] == [{"event_id": "evt-2"}]
    if limited["surfaces"]["apifit"]["available"]:
        assert limited["surfaces"]["apifit"]["rows"] == [{"event_id": "evt-2"}]

    invalid = check_query_parity([path], "delete from records")
    assert invalid["ok"] is True
    assert invalid["surfaces"]["python"]["ok"] is False
    assert invalid["surfaces"]["cli"]["ok"] is False
    if invalid["surfaces"]["apifit"]["available"]:
        assert invalid["surfaces"]["apifit"]["ok"] is False
    assert invalid["differences"] == []

    with pytest.raises(ValueError):
        check_query_parity([], "select *")
    with pytest.raises(ValueError):
        check_query_parity([path], "")


def test_interface_parity_marks_apifit_unavailable_when_wheel_missing(tmp_path: Path, monkeypatch):
    from uribus import query_api

    path = _fixture(tmp_path)

    def _missing(_name: str):
        raise ModuleNotFoundError("No module named 'apifit.engine'", name="apifit.engine")

    monkeypatch.setattr(query_api, "import_module", _missing)
    result = check_query_parity([path], "select event_id from records order by event_id")
    assert result["ok"] is True
    assert result["surfaces"]["apifit"] == {
        "available": False,
        "ok": None,
        "rows": None,
        "error": "apifit unavailable",
    }
