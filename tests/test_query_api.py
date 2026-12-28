import json
import os
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from uribus import query_api
from uribus.query import QueryError, query_paths, run_query
from uribus.query_api import (
    APIFIT_PROFILE_MODULES,
    apifit_profile_status,
    prepare_query,
    query_request,
)
from uribus.records import URIBUS_RECORD_SCHEMA, RecordError, read_records


@pytest.fixture
def paths(tmp_path):
    paths = [tmp_path / f"{n}.uribus.jsonl" for n in range(2)]
    for i, path in enumerate(paths):
        rows = [
            {"schema": URIBUS_RECORD_SCHEMA, "event_id": f"{i}-{j}", "run_id": "demo",
             "status": "ok", "metadata": {"ticket": "test"}, "urt": {"at_us": 100 + j}}
            for j in range(3)
        ]
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return paths


@pytest.mark.parametrize("sql", ["select *", "select status, count(*) group by status",
                                 "select event_id, metadata.ticket order by event_id desc limit 2"])
def test_streamed_files_preserve_native_rows(paths, sql):
    expected = run_query(read_records(paths), sql)
    result = query_paths(iter([*paths, paths[0]]), sql)
    assert result.rows == expected.rows
    assert result.record_count == 6


def test_limit_does_not_skip_strict_validation(paths):
    paths[1].write_text("bad json\n", encoding="utf-8")
    with pytest.raises(RecordError, match=r"1\.uribus\.jsonl:1: invalid JSON"):
        query_paths(paths, "select * limit 1")


def test_jsonl_ingest_is_streamed_once(paths, monkeypatch):
    from uribus import query

    original_iter = query.iter_jsonl
    original_ticket = query.record_ticket
    inserted = []

    def rows(path):
        for row in original_iter(path):
            yield row
            assert inserted[-1] == row["event_id"]

    def ticket(row):
        inserted.append(row["event_id"])
        return original_ticket(row)

    monkeypatch.setattr(query, "iter_jsonl", rows)
    monkeypatch.setattr(query, "record_ticket", ticket)
    result = query_paths(paths, "select event_id limit 1")
    assert result.record_count == len(inserted) == 6


def test_apifit_query_preview_and_native_execution(paths):
    pytest.importorskip("apifit.engine")
    args = {"runId": "demo", "query": "select event_id limit 2", "status": ["ok"]}
    plan = prepare_query(args)
    assert plan["executed"] is False
    assert plan["request"]["params"] == {"name": "uribus_query",
        "arguments": {"run_id": "demo", "sql": args["query"], "status": ["ok"]}}
    assert query_request(paths, args).rows == query_paths(paths, args["query"], run_id="demo").rows
    assert query_request(paths, {**args, "limit": 1}).rows == [{"event_id": "0-0"}]
    assert query_request(paths, {"sql": "select * limit 0", "limit": 3}).rows == []
    assert prepare_query({})["request"]["params"]["arguments"]["limit"] == 1000
    with pytest.raises(QueryError):
        prepare_query({"sql": "delete from records"})


@pytest.mark.parametrize("arguments", [
    {"paths": ["other"]}, {"engine": "remote"}, {"limit": -1}, {"limit": True},
    {"limit": 1001}, {"run_id": "a", "runId": "b"}, {"sql": "select *", "query": "select status"},
])
def test_invalid_requests_fail_before_file_selection(arguments):
    apifit_mapping = pytest.importorskip("apifit.mapping")
    with pytest.raises(apifit_mapping.Incompatible):
        query_request(["nonexistent"], arguments)


def test_missing_apifit_raises_clear_dependency_error(monkeypatch):
    def _missing(_name: str):
        raise ModuleNotFoundError("No module named 'apifit.engine'", name="apifit.engine")

    monkeypatch.setattr(query_api, "import_module", _missing)
    with pytest.raises(ModuleNotFoundError, match=r"tests/apifit/requirements\.txt"):
        prepare_query({})


def test_apifit_requirements_pins_private_wheel_offline():
    req = (Path(__file__).resolve().parent / "apifit" / "requirements.txt").read_text(encoding="utf-8")
    lines = [line.strip() for line in req.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    assert "--no-index" in lines
    assert "apifit==0.4.1" in lines


def test_apifit_shared_profile_enforced_when_required():
    pyproject = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    extras = pyproject["project"]["optional-dependencies"]
    assert "apifit-profile" in extras
    joined = "\n".join(extras["apifit-profile"])
    for pkg in ("pytest", "jsonschema", "rfc3339-validator"):
        assert pkg in joined
    if os.environ.get("URIBUS_REQUIRE_APIFIT") == "1":
        status = apifit_profile_status()
        assert status["ready"] is True
        assert status["missing"] == []


def test_apifit_profile_status_reports_missing_dependencies(monkeypatch):
    def _fake_import(name: str):
        if name in ("apifit.engine", "jsonschema"):
            raise ModuleNotFoundError(f"No module named '{name}'", name=name)
        return object()

    monkeypatch.setattr(query_api, "import_module", _fake_import)
    status = apifit_profile_status()
    assert status["ready"] is False
    assert status["missing"] == ["apifit.engine", "jsonschema"]
    assert status["optionalExtra"] == "apifit-profile"
    assert status["wheelRequirements"] == "tests/apifit/requirements.txt"
    assert status["executionAuthority"] is False


def test_apifit_profile_status_reports_ready_when_all_present(monkeypatch):
    monkeypatch.setattr(query_api, "import_module", lambda _name: object())
    status = apifit_profile_status()
    assert status["ready"] is True
    assert status["missing"] == []
    assert status["available"] == list(APIFIT_PROFILE_MODULES)


def test_missing_jsonschema_raises_clear_profile_error(monkeypatch):
    def _fake_import(name: str):
        if name == "apifit.engine":
            return SimpleNamespace(fit=lambda *_a, **_kw: {})
        if name == "jsonschema":
            raise ModuleNotFoundError("No module named 'jsonschema'", name="jsonschema")
        return object()

    monkeypatch.setattr(query_api, "import_module", _fake_import)
    with pytest.raises(ModuleNotFoundError, match=r"apifit-profile.*tests/apifit/requirements\.txt"):
        prepare_query({})


def test_prepare_query_rejects_non_mapping_arguments():
    for bad in (None, [], "select *"):
        with pytest.raises(TypeError, match="query arguments must be a mapping"):
            prepare_query(bad)  # type: ignore[arg-type]
