from __future__ import annotations

import json
from pathlib import Path

from uribus.tui import TuiState, apply_sort, load_tui_rows


def row(event_id: str, at_us: int, *, status="succeeded", run_id="run-1", summary=None):
    return {
        "event_id": event_id,
        "kind": "log",
        "status": status,
        "stage": "completed",
        "run_id": run_id,
        "urt_at": f"2026-12-12T00:00:{at_us % 60:02d}Z",
        "at_us": at_us,
        "uri": {"raw": f"proc://test/{event_id}"},
        "uri_raw": f"proc://test/{event_id}",
        "summary": summary or f"summary {event_id}",
        "metadata": {"step_id": "step-1"},
    }


def test_filter_sort_group_and_selection():
    rows = [row("evt-1", 10, run_id="run-a"), row("evt-2", 20, status="failed", run_id="run-b"), row("evt-3", 30, run_id="run-a")]
    state = TuiState(rows=rows)
    assert [r["event_id"] for r in state.visible_rows()] == ["evt-3", "evt-2", "evt-1"]
    state.filter_text = "failed"
    assert [r["event_id"] for r in state.visible_rows()] == ["evt-2"]
    state.filter_text = ""
    state.group_by_run = True
    assert [key for key, _ in state.grouped_rows()] == ["run-a", "run-b"]
    state.select(99)
    assert state.selected == 2
    state.move(-1)
    assert state.selected == 1


def test_plan_view_orders_template_intent_log():
    rows = [
        row("evt-t", 10, run_id="run-1"),
        row("evt-i", 20, run_id="run-1"),
        row("evt-l", 30, status="failed", run_id="run-1"),
    ]
    rows[0]["kind"] = "template"
    rows[0]["status"] = "defined"
    rows[1]["kind"] = "intent"
    rows[1]["status"] = "planned"
    rows[1]["causation_id"] = "evt-t"
    rows[2]["kind"] = "log"
    rows[2]["causation_id"] = "evt-i"
    state = TuiState(rows=rows, sort="urt_at")
    state.select(2)
    lines = state.plan_lines()
    assert lines[0] == "run: run-1"
    assert lines[1] == "plan: template -> intent -> log"
    rendered = "\n".join(lines)
    assert rendered.index("[T]") < rendered.index("[I]") < rendered.index("[L]")
    assert "caused by evt-i" in rendered
    state.plan_view = True
    assert any("plan: template -> intent -> log" in line for line in state.render(width=140, height=20))


def test_detail_export_and_render(tmp_path: Path):
    rows = [row("evt-1", 10), row("evt-2", 20, status="failed")]
    state = TuiState(rows=rows, sort="-urt_at", source_label="test")
    state.select(0)
    assert state.is_failure(state.selected_row())
    detail = state.detail_lines()
    assert any("event_id: evt-2" in line for line in detail)
    lines = state.render(width=120, height=12)
    assert any("summary evt-2" in line for line in lines)
    target = state.export(tmp_path / "out.jsonl", "jsonl")
    assert json.loads(target.read_text().splitlines()[0])["event_id"] == "evt-2"
    state.detail = True
    assert any("record:" in line for line in state.render(width=120, height=30))


def test_reload_preserves_selection_and_load(tmp_path: Path):
    path = tmp_path / "records.jsonl"
    rows = [row("evt-1", 10), row("evt-2", 20)]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    loaded = load_tui_rows([path])
    assert [r["event_id"] for r in loaded] == ["evt-1", "evt-2"]
    state = TuiState(rows=loaded, sort="urt_at", selected=1)
    updated = state.with_rows([row("evt-1", 10), row("evt-2", 20), row("evt-3", 30)])
    assert updated.selected_row()["event_id"] == "evt-2"
    assert apply_sort(loaded, "-urt_at")[0]["event_id"] == "evt-2"


def test_table_scrolls_to_the_selection_and_marks_failures():
    rows = [row(f"evt-{index:02d}", index, status="failed" if index == 48 else "succeeded") for index in range(50)]
    state = TuiState(rows=rows, sort="urt_at")
    state.select(49)
    lines = state.render(width=160, height=12)
    assert len(lines) == 12
    assert [line for line in lines if line.startswith(">")][0].count("evt-49")
    assert [line for line in lines if line.startswith(" !")][0].count("evt-48")
    assert "R group" in lines[-1]
    state.select(0)
    assert any(line.startswith(">") and "evt-00" in line for line in state.render(width=160, height=12))


def test_grouping_keeps_runs_contiguous():
    rows = [row("evt-1", 10, run_id="a"), row("evt-2", 20, run_id="b"), row("evt-3", 30, run_id="a")]
    state = TuiState(rows=rows, sort="urt_at", group_by_run=True)
    assert [item["event_id"] for item in state.visible_rows()] == ["evt-1", "evt-3", "evt-2"]
    assert sum("-- run" in line for line in state.render(width=160, height=20)) == 2


def test_sort_accepts_mixed_types_and_dotted_fields():
    rows = [{"event_id": "a", "x": "t"}, {"event_id": "b", "x": 2}, {"event_id": "c"}, {"event_id": "d", "x": {"k": 1}}]
    assert [item["event_id"] for item in apply_sort(rows, "x")] == ["c", "b", "a", "d"]
    nested = [{"event_id": "a", "metadata": {"n": 10}}, {"event_id": "b", "metadata": {"n": 9}}]
    assert [item["event_id"] for item in apply_sort(nested, "metadata.n")] == ["b", "a"]
