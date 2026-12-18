"""Terminal UI model and a thin curses adapter for UriBus record streams.

The state, filtering, sorting, grouping, detail and export helpers are plain
Python and are exercised headlessly. ``run_tui`` only performs terminal I/O and
reloads the stream on a timer, so live tail behaviour can be tested without a
terminal.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from .records import (
    expand_record_paths,
    group_by_run,
    normalize_record,
    read_records,
    record_field,
    record_time_us,
)

DEFAULT_SORTS = ("-urt_at", "urt_at", "-status", "status", "-kind", "kind", "run_id", "-run_id")
DEFAULT_HIGHLIGHT_STATUSES = frozenset({"failed", "blocked", "error"})
_KEY_HELP = (
    "j/k move   g/G top/bottom   / filter   s sort   o sort prompt   R group   p plan"
    "   Enter detail   e export   r reload   q quit"
)
_TABLE_FIELDS = ("urt_at", "kind", "status", "run_id", "uri", "summary")


def load_tui_rows(paths: Iterable[str | Path], *, strict: bool = False) -> list[dict[str, Any]]:
    return [normalize_record(record, strict=strict) for record in read_records(paths, strict=strict)]


def _sort_key(row: Mapping[str, Any], sort: str) -> tuple[Any, ...]:
    field_name = sort.strip()
    descending = field_name.startswith("-")
    if descending or field_name.startswith("+"):
        field_name = field_name[1:]
    lowered = field_name.lower()
    if lowered in {"urt_at", "at", "time", "timestamp"}:
        value: Any = record_time_us(row) or 0
    elif lowered in {"uri", "text"}:
        value = str(row.get("uri") if isinstance(row.get("uri"), str) else row.get("uri_raw") or "")
    else:
        value = record_field(row, field_name)
    # Streams mix producers, so one field may hold numbers, text and nothing.
    if value is None or value == "":
        rank, value = 0, ""
    elif isinstance(value, (int, float)):
        rank = 1
    else:
        rank, value = 2, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return (rank, value, str(row.get("event_id") or ""))


def apply_sort(rows: Iterable[Mapping[str, Any]], sort: str) -> list[dict[str, Any]]:
    descending = sort.strip().startswith("-")
    field_name = sort.strip().lstrip("+-")
    if not field_name:
        raise ValueError("Sort field is empty")
    ordered = sorted(rows, key=lambda row: _sort_key(row, field_name), reverse=descending)
    return [dict(row) for row in ordered]


def _matches_filter(row: Mapping[str, Any], needle: str) -> bool:
    if not needle:
        return True
    haystack = " ".join(
        str(row.get(key) or "")
        for key in ("event_id", "kind", "status", "stage", "run_id", "uri", "uri_raw", "summary", "source")
    ).lower()
    return needle.lower() in haystack or needle.lower() in json.dumps(row, ensure_ascii=False).lower()


@dataclass
class TuiState:
    rows: list[dict[str, Any]] = field(default_factory=list)
    filter_text: str = ""
    sort: str = "-urt_at"
    group_by_run: bool = False
    selected: int = 0
    detail: bool = False
    plan_view: bool = False
    source_label: str = ""
    highlight_statuses: frozenset[str] = DEFAULT_HIGHLIGHT_STATUSES
    message: str = ""

    def with_rows(self, rows: Iterable[Mapping[str, Any]], *, preserve_selection: bool = True) -> "TuiState":
        selected_event = None
        if preserve_selection:
            visible = self.visible_rows()
            if 0 <= self.selected < len(visible):
                selected_event = visible[self.selected].get("event_id")
        updated = TuiState(
            rows=[dict(row) for row in rows],
            filter_text=self.filter_text,
            sort=self.sort,
            group_by_run=self.group_by_run,
            detail=self.detail,
            plan_view=self.plan_view,
            source_label=self.source_label,
            highlight_statuses=self.highlight_statuses,
            message=self.message,
        )
        if selected_event:
            for index, row in enumerate(updated.visible_rows()):
                if row.get("event_id") == selected_event:
                    updated.selected = index
                    break
        updated.clamp_selection()
        return updated

    def visible_rows(self) -> list[dict[str, Any]]:
        filtered = [row for row in self.rows if _matches_filter(row, self.filter_text)]
        ordered = apply_sort(filtered, self.sort)
        if not self.group_by_run:
            return ordered
        # Keep each run contiguous; runs follow the order of their first sorted record.
        return [row for rows in group_by_run(ordered).values() for row in rows]

    def grouped_rows(self) -> list[tuple[str, list[dict[str, Any]]]]:
        groups: dict[str, list[dict[str, Any]]] = {}
        order: list[str] = []
        for row in self.visible_rows():
            key = str(row.get("run_id") or "(no run)")
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append(row)
        return [(key, groups[key]) for key in order]

    def clamp_selection(self) -> None:
        total = len(self.visible_rows())
        if total == 0:
            self.selected = 0
        else:
            self.selected = max(0, min(self.selected, total - 1))

    def select(self, index: int) -> None:
        self.selected = index
        self.clamp_selection()

    def move(self, delta: int) -> None:
        self.select(self.selected + delta)

    def selected_row(self) -> dict[str, Any] | None:
        visible = self.visible_rows()
        if not visible:
            return None
        self.clamp_selection()
        return visible[self.selected]

    def toggle_detail(self) -> None:
        self.detail = not self.detail

    def toggle_plan(self) -> None:
        self.plan_view = not self.plan_view

    def cycle_sort(self, direction: int = 1) -> None:
        sorts = list(DEFAULT_SORTS)
        try:
            current = sorts.index(self.sort)
        except ValueError:
            current = -1
        self.sort = sorts[(current + direction) % len(sorts)]

    def toggle_group(self) -> None:
        self.group_by_run = not self.group_by_run

    def is_failure(self, row: Mapping[str, Any]) -> bool:
        return str(row.get("status") or "").lower() in self.highlight_statuses

    def plan_lines(self) -> list[str]:
        """Render the selected run as a template -> intent -> log chain."""
        row = self.selected_row()
        if row is None:
            return ["(no record selected)"]
        run_id = row.get("run_id")
        if run_id not in (None, ""):
            rows = [item for item in self.rows if str(item.get("run_id") or "") == str(run_id)]
        else:
            rows = [row]
        rows = apply_sort(rows, "urt_at")
        markers = {"template": "T", "intent": "I", "log": "L", "trigger": "R", "sensor": "S"}
        lines = [
            f"run: {run_id or '(no run)'}",
            "plan: template -> intent -> log",
        ]
        for item in rows:
            kind = str(item.get("kind") or "")
            marker = markers.get(kind, "?")
            lines.append(
                f"[{marker}] {item.get('urt_at') or '-'} "
                f"{kind or '-':<8} {str(item.get('status') or '-'):<10} {item.get('event_id') or '-'}"
            )
            summary = str(item.get("summary") or "")
            if summary:
                lines.append(f"    {summary}")
            causation = item.get("causation_id")
            if causation:
                lines.append(f"    caused by {causation}")
        return lines

    def detail_lines(self) -> list[str]:
        row = self.selected_row()
        if row is None:
            return ["(no record selected)"]
        lines = [
            f"event_id: {row.get('event_id') or '-'}",
            f"kind/status/stage: {row.get('kind') or '-'} / {row.get('status') or '-'} / {row.get('stage') or '-'}",
            f"run: {row.get('run_id') or '-'} (parent {row.get('parent_run_id') or '-'})",
            f"source: {row.get('source') or '-'}  actor: {row.get('actor') or '-'}",
            f"uri: {row.get('uri') if isinstance(row.get('uri'), str) else row.get('uri_raw') or '-'}",
            f"at: {row.get('urt_at') or '-'}",
            f"summary: {row.get('summary') or '-'}",
            "metadata:",
            json.dumps(row.get("metadata") or {}, indent=2, ensure_ascii=False),
            "record:",
            json.dumps(row, indent=2, ensure_ascii=False),
        ]
        return lines

    def render(self, width: int = 120, height: int = 24) -> list[str]:
        visible = self.visible_rows()
        header = (
            f"{self.source_label or 'UriBus'} | {len(visible)}/{len(self.rows)} records"
            f" | sort {self.sort} | filter {self.filter_text or '-'}"
            f" | {'grouped' if self.group_by_run else 'flat'}"
        )
        lines = [header[:width]]
        if self.detail:
            lines.extend(line[:width] for line in self.detail_lines())
            return lines[:height]
        if self.plan_view:
            lines.extend(line[:width] for line in self.plan_lines())
            lines.append(self._footer())
            return lines[:height]
        table_widths = [27, 9, 10, 16, 30, max(10, width - 104)]
        lines.append(("  " + _format_row(_TABLE_FIELDS, table_widths, width - 2))[:width])
        lines.append("-" * min(width, sum(table_widths) + 2 * len(table_widths)))
        # Layout entries are (row index, None) or (None, run header); only the window is formatted.
        layout: list[tuple[int | None, str | None]] = []
        selected_line = 0
        previous = None
        for index, row in enumerate(visible):
            group = str(row.get("run_id") or "(no run)")
            if self.group_by_run and (index == 0 or group != previous):
                layout.append((None, group))
            previous = group
            if index == self.selected:
                selected_line = len(layout)
            layout.append((index, None))
        capacity = max(0, height - len(lines) - 1)
        offset = max(0, selected_line - capacity + 1)
        for row_number, group_name in layout[offset:offset + capacity]:
            if row_number is None:
                lines.append(f"-- run {group_name} --"[:width])
                continue
            row = visible[row_number]
            values = (
                str(row.get("urt_at") or ""),
                str(row.get("kind") or ""),
                str(row.get("status") or ""),
                str(row.get("run_id") or ""),
                str(row.get("uri") if isinstance(row.get("uri"), str) else row.get("uri_raw") or ""),
                str(row.get("summary") or ""),
            )
            marker = ">" if row_number == self.selected else " "
            alert = "!" if self.is_failure(row) else " "
            lines.append((marker + alert + _format_row(values, table_widths, width - 2))[:width])
        if not visible:
            lines.append("(no records match the current filter)")
        lines.append(self._footer())
        return lines[:height]

    def _footer(self) -> str:
        return _KEY_HELP + (f"   [{self.message}]" if self.message else "")

    def export(self, path: str | Path, fmt: str = "jsonl") -> Path:
        from .query import format_rows

        target = Path(path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        text = format_rows(self.visible_rows(), fmt)
        target.write_text(text + ("\n" if text else ""), encoding="utf-8")
        return target


def _clip(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if len(text) <= width:
        return text.ljust(width)
    if width == 1:
        return "…"
    return text[: width - 1] + "…"


def _format_row(values: Sequence[str], widths: Sequence[int], width: int) -> str:
    cells = [_clip(str(value), widths[index]) for index, value in enumerate(values)]
    return "  ".join(cells)[:width]


def _line_style(line: str) -> str | None:
    """Name the highlight of one rendered table line."""
    if line.startswith(">"):
        return "selected"
    if line.startswith(" !"):
        return "failure"
    return None


def run_tui(
    paths: Iterable[str | Path] | None = None,
    *,
    fetcher: Callable[[], Iterable[Mapping[str, Any]]] | None = None,
    refresh_seconds: float = 1.0,
    title: str = "UriBus",
    initial_sort: str = "-urt_at",
    group_by_run: bool = False,
    highlight_statuses: Iterable[str] = DEFAULT_HIGHLIGHT_STATUSES,
    export_path: str | Path = "uribus-export.jsonl",
) -> int:
    """Run the curses live-tail UI; returns 0 on a normal quit."""
    import curses

    if fetcher is None:
        if paths is None:
            raise ValueError("run_tui requires paths or a fetcher")
        sources = list(paths)
        expand_record_paths(sources)  # report a wrong path before the terminal switches mode

        def _default_fetcher() -> list[dict[str, Any]]:
            # Expand on every reload so that new run files in a directory appear.
            return load_tui_rows(sources)

        fetcher = _default_fetcher

    state = TuiState(
        rows=list(fetcher()),
        sort=initial_sort,
        group_by_run=group_by_run,
        source_label=title,
        highlight_statuses=frozenset(highlight_statuses),
    )

    def _prompt(stdscr: Any, label: str) -> str:
        height, width = stdscr.getmaxyx()
        stdscr.timeout(-1)
        curses.echo()
        try:
            try:
                curses.curs_set(1)
            except curses.error:
                pass
            stdscr.move(height - 1, 0)
            stdscr.clrtoeol()
            stdscr.addnstr(height - 1, 0, label, max(0, width - 1))
            raw = stdscr.getstr(height - 1, min(len(label), max(0, width - 1)), max(1, width - len(label) - 2))
            return raw.decode("utf-8", "replace")
        except curses.error:
            return ""
        finally:
            curses.noecho()
            stdscr.timeout(250)
            try:
                curses.curs_set(0)
            except curses.error:
                pass

    def _loop(stdscr: Any) -> int:
        nonlocal state
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        try:
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_RED, -1)
            curses.init_pair(2, curses.COLOR_YELLOW, -1)
            has_colors = True
        except curses.error:
            has_colors = False
        stdscr.timeout(250)
        last_reload = time.monotonic()
        while True:
            if time.monotonic() - last_reload >= refresh_seconds:
                try:
                    state = state.with_rows(list(fetcher()))
                    if state.message.startswith("reload failed"):
                        state.message = ""
                except Exception as exc:  # keep the last stable view
                    state.message = f"reload failed: {exc}"
                last_reload = time.monotonic()
            stdscr.erase()
            height, width = stdscr.getmaxyx()
            lines = state.render(width=width, height=max(1, height - 1))
            table = not state.detail and not state.plan_view
            for row_index, line in enumerate(lines[: max(0, height - 1)]):
                style = _line_style(line) if table and row_index > 2 else None
                attributes = {"selected": curses.A_BOLD, "failure": curses.A_NORMAL}.get(style or "", curses.A_NORMAL)
                if has_colors and style:
                    attributes |= curses.color_pair(2 if style == "selected" else 1)
                try:
                    stdscr.addnstr(row_index, 0, line, max(0, width - 1), attributes)
                except curses.error:
                    pass
            stdscr.refresh()
            key = stdscr.getch()
            if key == -1:
                continue
            if key in (ord("q"), 27):
                return 0
            if key in (ord("j"), curses.KEY_DOWN):
                state.move(1)
            elif key in (ord("k"), curses.KEY_UP):
                state.move(-1)
            elif key == ord("g"):
                state.select(0)
            elif key == ord("G"):
                state.select(len(state.visible_rows()) - 1)
            elif key == ord("s"):
                state.cycle_sort()
            elif key == ord("R"):
                state.toggle_group()
            elif key == ord("p"):
                state.toggle_plan()
            elif key == ord("o"):
                text = _prompt(stdscr, "sort: ")
                if text.strip():
                    state.sort = text.strip()
                    state.selected = 0
            elif key in (10, 13, curses.KEY_ENTER):
                state.toggle_detail()
            elif key == ord("r"):
                try:
                    state = state.with_rows(list(fetcher()))
                    state.message = "reloaded"
                except Exception as exc:
                    state.message = f"reload failed: {exc}"
                last_reload = time.monotonic()
            elif key == ord("/"):
                text = _prompt(stdscr, "filter: ")
                state.filter_text = text.strip()
                state.selected = 0
            elif key == ord("e"):
                try:
                    target = state.export(export_path)
                    state.message = f"exported {target}"
                except Exception as exc:
                    state.message = f"export failed: {exc}"

    try:
        return curses.wrapper(_loop)
    except curses.error as exc:
        raise RuntimeError(f"The terminal UI needs an interactive terminal: {exc}") from exc
