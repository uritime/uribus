"""Run the command as a separate process, as a shell user does."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from uribus.record_builder import build_record
from uribus.records import write_jsonl

SRC = Path(__file__).resolve().parents[1] / "src"


def environment() -> dict[str, str]:
    # curses prefers COLUMNS and LINES over the real size of the terminal.
    ignored = {"URIBUS_RECORD_PATH", "COLUMNS", "LINES"}
    env = {key: value for key, value in os.environ.items() if key not in ignored}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(SRC), env.get("PYTHONPATH")]))
    env["TERM"] = "xterm"
    return env


def uribus(*arguments: str, **options) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "uribus", *arguments],
        capture_output=True, text=True, timeout=60, env=environment(), **options,
    )


def make(index: int):
    return build_record(
        kind="log", uri=f"proc://demo/{index}", event_id=f"evt-{index}", at_us=1_780_000_000_000_000 + index,
        actor="agent:test",
    )


@pytest.fixture
def stream(tmp_path: Path) -> Path:
    path = tmp_path / "run.jsonl"
    write_jsonl(path, [make(1), make(2)])
    return path


def test_descending_sort_is_accepted_from_process_arguments(stream):
    result = uribus("query", "select event_id", "--path", str(stream), "--sort", "-urt_at", "--jsonl")
    assert result.returncode == 0, result.stderr
    assert [json.loads(line)["event_id"] for line in result.stdout.splitlines()] == ["evt-2", "evt-1"]


@pytest.mark.parametrize(
    "arguments",
    [
        ("call", "proc://demo/a", "--api-url", "http://127.0.0.1:1"),
        ("query", "select", "--path", "{stream}"),
        ("query", "--path", "{stream}.missing"),
        ("query", "--path", "{stream}", "--limit", "-1"),
        ("tui", "--path", "{stream}.missing"),
    ],
)
def test_failures_are_one_line_messages(stream, arguments):
    result = uribus(*(item.format(stream=stream) for item in arguments), stdin=subprocess.DEVNULL)
    assert result.returncode == 2
    assert result.stderr.startswith("uribus: ") and len(result.stderr.splitlines()) == 1


def test_closed_output_pipe_is_quiet(tmp_path):
    path = tmp_path / "many.jsonl"
    write_jsonl(path, [make(index) for index in range(2000)])
    process = subprocess.Popen(
        [sys.executable, "-m", "uribus", "query", "--path", str(path), "--jsonl"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment(),
    )
    process.stdout.readline()
    process.stdout.close()
    stderr = process.stderr.read()
    process.stderr.close()
    assert process.wait(timeout=60) == 0
    assert stderr == b""


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pseudo-terminal")
def test_tui_starts_tails_a_new_file_and_quits(stream):
    import fcntl
    import pty
    import select
    import struct
    import termios

    primary, secondary = pty.openpty()
    fcntl.ioctl(secondary, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 160, 0, 0))
    process = subprocess.Popen(
        [sys.executable, "-m", "uribus", "tui", "--path", str(stream.parent), "--refresh", "0.1"],
        stdin=secondary, stdout=secondary, stderr=secondary, env=environment(), start_new_session=True,
    )
    os.close(secondary)
    output = b""

    def read_until(marker: bytes) -> None:
        nonlocal output
        deadline = time.monotonic() + 30
        while marker not in output:
            assert time.monotonic() < deadline, output[-2000:]
            if select.select([primary], [], [], 0.2)[0]:
                output += os.read(primary, 65536)

    try:
        read_until(b"proc://demo/2")
        write_jsonl(stream.parent / "second.jsonl", [make(3)])
        read_until(b"proc://demo/3")
        os.write(primary, b"jRp")
        read_until(b"template -> intent -> log")
        os.write(primary, b"q")
        assert process.wait(timeout=30) == 0
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        os.close(primary)
