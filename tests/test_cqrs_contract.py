"""BUS-003 CQRS command/query/event separation contract tests."""
from __future__ import annotations

from contextlib import closing
import hashlib
from pathlib import Path

from uribus.cli import main as cli_main
from uribus.query import query_paths
from uribus.query_api import prepare_query, query_tool
from uribus.records import URIBUS_RECORD_SCHEMA, write_jsonl
from urtlog import AccessContext, UriBus, UrtLogStore


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(tmp_path: Path) -> Path:
    path = tmp_path / "records.uribus.jsonl"
    write_jsonl(
        path,
        [
            {
                "schema": URIBUS_RECORD_SCHEMA,
                "event_id": "evt-1",
                "kind": "log",
                "source": "test",
                "urt": {"at_us": 1_700_000_000_000_000, "at": "2023-11-14T22:13:20Z"},
                "uri": {"raw": "proc://test/evt-1"},
                "status": "succeeded",
            }
        ],
        append=False,
    )
    return path


def test_query_surfaces_are_read_only_and_annotations_declare_it(tmp_path: Path, capsys):
    path = _fixture(tmp_path)
    before_sha = _sha(path)
    before_mtime = path.stat().st_mtime_ns
    path.chmod(0o444)
    try:
        tool = query_tool()
        assert tool["annotations"] == {"readOnlyHint": True, "destructiveHint": False}
        assert tool["inputSchema"]["additionalProperties"] is False

        result = query_paths([path], "select event_id from records")
        assert result.rows == [{"event_id": "evt-1"}]
        assert _sha(path) == before_sha
        assert path.stat().st_mtime_ns == before_mtime

        try:
            preview = prepare_query({"query": "select event_id from records", "runId": "none"})
        except ModuleNotFoundError:
            preview = None
        if preview is not None:
            assert preview["executed"] is False
        assert _sha(path) == before_sha

        code = cli_main(["query", "select event_id from records", "--path", str(path), "--format", "jsonl"])
        assert code == 0
        captured = capsys.readouterr()
        assert '"evt-1"' in captured.out
        assert _sha(path) == before_sha
        assert path.stat().st_mtime_ns == before_mtime

        try:
            from uribus.query_api import query_request
        except ImportError:
            query_request = None
        if query_request is not None:
            try:
                api_result = query_request([path], {"sql": "select event_id from records"})
            except ModuleNotFoundError:
                api_result = None
            if api_result is not None:
                assert api_result.rows == [{"event_id": "evt-1"}]
                assert _sha(path) == before_sha
    finally:
        path.chmod(0o644)


def test_plan_only_and_normal_commands_emit_separated_linked_events(tmp_path: Path):
    state = tmp_path / "state"
    invocations = []
    uri = "proc://cqrs/contract/run"

    with UrtLogStore(state) as store, closing(UriBus(store)) as bus:
        def handler(arguments, _envelope):
            invocations.append(arguments.get("value"))
            return {"value": arguments.get("value")}

        bus.register_handler(uri, handler, allowed_roles=("writer",))
        planned = bus.call(
            uri,
            {"value": 1},
            actor="tester",
            roles=("writer",),
            idempotency_key="plan-only-1",
            plan_only=True,
        )
        assert planned["status"] == "planned"
        assert invocations == []

        ctx = AccessContext(principal="tester", roles=frozenset({"writer"}), max_sensitivity="secret")
        intents = store.query(ctx, kind="intent", source="uribus", limit=10)
        logs = store.query(ctx, kind="log", source="uribus", limit=10)
        assert [row["event_id"] for row in intents] == [planned["plan_event_id"]]
        assert logs == []
        assert store.get_record(planned["plan_event_id"]).status == "planned"

        executed = bus.call(
            uri,
            {"value": 2},
            actor="tester",
            roles=("writer",),
            idempotency_key="execute-1",
        )
        assert executed["status"] == "succeeded"
        assert invocations == [2]
        log_record = store.get_record(executed["log_event_id"])
        assert log_record is not None
        assert log_record.kind == "log"
        assert log_record.causation_id == executed["plan_event_id"]
        chain_before = store.verify_chain()
        assert chain_before["ok"] is True

        queried = store.query(ctx, kind="log", source="uribus", limit=10)
        assert [row["event_id"] for row in queried] == [executed["log_event_id"]]
        chain_after = store.verify_chain()
        assert chain_after == chain_before
        assert chain_after["ok"] is True
