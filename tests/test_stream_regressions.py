"""Regressions found while auditing the 0.1.0 query, stream and loopback surfaces."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from uribus.live_client import call_uribus_procedure
from uribus.query import QueryError, parse_query, query_paths, run_query
from uribus.record_builder import build_record
from uribus.records import RecordError, expand_record_paths, read_jsonl, read_records, write_jsonl


def make(event_id: str, **options):
    options.setdefault("summary", event_id)
    return build_record(kind="log", uri=f"proc://demo/{event_id}", event_id=event_id, actor="agent:test", **options)


RECORDS = [make("evt-1", summary="Błąd: żółty", run_id="run_1"), make("evt-2", summary="ok", run_id="runX1")]


def ids(result):
    return [row["event_id"] for row in result.rows]


@pytest.mark.parametrize(
    "sql",
    [
        "select event_id where summary = 'Błąd: żółty'",
        "select event_id where summary like '%żół%'",
        "select event_id where text like '%BŁĄD%'",
        r"select event_id where summary = 'B\u0142ąd: żółty'",
    ],
)
def test_non_ascii_literals_match(sql):
    assert ids(run_query(RECORDS, sql)) == ["evt-1"]


def test_string_escapes_keep_their_meaning():
    assert parse_query(r"select * where summary = 'it''s\t\\ \x41 \% ż'").where[3].value == "it's\t\\ A \\% ż"
    with pytest.raises(QueryError, match="Invalid string literal"):
        parse_query(r"select * where summary = '\x4'")


def test_text_filter_is_literal_and_case_insensitive():
    assert ids(run_query(RECORDS, text="RUN_1")) == ["evt-1"]
    assert ids(run_query(RECORDS, text="BŁĄD")) == ["evt-1"]
    assert ids(run_query(RECORDS, text="%")) == []


def test_limit_rejects_negative_and_fractional_values():
    with pytest.raises(QueryError):
        run_query(RECORDS, limit=-1)
    with pytest.raises(QueryError):
        parse_query("select * limit 1.9")
    assert run_query(RECORDS, limit=0).rows == []


def test_interval_accepts_fractions_and_short_units():
    assert parse_query("select * where urt_at > now() - interval 1.5 hour").where[3].value == 5400
    assert parse_query("select * since interval 5 min").where[1].value == 300
    with pytest.raises(QueryError, match="Unsupported interval unit"):
        parse_query("select * since interval 5 fortnight")


def test_select_alias_cannot_change_the_statement():
    alias = 'x" , (select 41+1) as "y'
    escaped = alias.replace('"', '\\"')
    assert run_query(RECORDS[:1], f'select kind as "{escaped}"').rows == [{alias: "log"}]


def test_heterogeneous_columns_and_unrepresentable_numbers():
    record = {**RECORDS[0], "actor": {"id": "x"}, "source": ["a"], "stage": 2**70}
    row = run_query([record], "select actor, source, stage").rows[0]
    assert (json.loads(row["actor"]), json.loads(row["source"]), row["stage"]) == ({"id": "x"}, ["a"], str(2**70))
    with pytest.raises(QueryError, match="cannot be executed"):
        run_query(RECORDS, f"select * where metadata.n = {2**70}")


def test_glob_matches_inside_directory_names(tmp_path: Path, monkeypatch):
    for name in ("a", "b"):
        write_jsonl(tmp_path / name / "runs" / "r.jsonl", [make(f"evt-{name}")])
    assert len(expand_record_paths([tmp_path / "*" / "runs" / "*.jsonl"])) == 2
    assert len(expand_record_paths([tmp_path / "**" / "*.jsonl"])) == 2
    monkeypatch.chdir(tmp_path)
    assert len(expand_record_paths(["*/runs/*.jsonl"])) == 2
    literal = tmp_path / "run[1].jsonl"
    write_jsonl(literal, RECORDS)
    assert expand_record_paths([literal]) == [literal]


@pytest.mark.parametrize("append", [True, False])
def test_rejected_batch_leaves_the_stream_unchanged(tmp_path: Path, append):
    path = tmp_path / "r.jsonl"
    assert write_jsonl(path, RECORDS) == 2
    before = path.read_bytes()
    with pytest.raises(RecordError):
        write_jsonl(path, [make("evt-3"), {"schema": "other"}], append=append)
    assert path.read_bytes() == before


def test_append_repairs_a_missing_line_ending(tmp_path: Path):
    path = tmp_path / "r.jsonl"
    path.write_text(json.dumps(RECORDS[0]), encoding="utf-8")
    write_jsonl(path, [])
    assert not path.read_bytes().endswith(b"\n")
    write_jsonl(path, RECORDS[1:])
    assert [row["event_id"] for row in read_jsonl(path)] == ["evt-1", "evt-2"]


def test_only_a_tolerant_reader_skips_an_unfinished_last_line(tmp_path: Path):
    path = tmp_path / "r.jsonl"
    write_jsonl(path, RECORDS)
    partial = json.dumps(make("evt-3", summary="żółty"), ensure_ascii=False).encode("utf-8")
    cut = partial.index("ż".encode()) + 1  # in the middle of one UTF-8 character
    with path.open("ab") as stream:
        stream.write(partial[:cut])
    assert len(read_records([path], strict=False)) == 2
    with pytest.raises(RecordError, match=":3: invalid JSON"):
        query_paths([path])
    with path.open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(RecordError, match=":3: invalid JSON"):
        read_records([path], strict=False)


def test_time_outside_the_calendar_is_a_record_error():
    with pytest.raises(RecordError, match="out of range"):
        run_query([{"event_id": "evt-x", "at_us": 10**20}])
    assert ids(run_query([{"event_id": "evt-x", "at_us": float("inf")}], "select event_id")) == ["evt-x"]


@pytest.fixture
def service():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", requests
    server.shutdown()
    server.server_close()
    thread.join()


def test_call_sends_optional_request_fields_only_when_set(service):
    url, requests = service
    call_uribus_procedure(url, "proc://demo/a")
    call_uribus_procedure(url, "proc://demo/a", {"n": 1}, tenant="t1", idempotency_key="k1", plan_only=True)
    assert requests == [
        {"uri": "proc://demo/a", "arguments": {}},
        {"uri": "proc://demo/a", "arguments": {"n": 1}, "tenant": "t1", "idempotency_key": "k1", "plan_only": True},
    ]
    with pytest.raises(ValueError, match="mapping"):
        call_uribus_procedure(url, "proc://demo/a", ["n"])


def test_unreachable_service_is_a_runtime_error():
    with pytest.raises(RuntimeError, match="not reachable"):
        call_uribus_procedure("http://127.0.0.1:1", "proc://demo/a", {}, timeout_seconds=2)
