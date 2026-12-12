"""URI decomposition used by 5-mode record builders and query filters."""

from __future__ import annotations

import urllib.parse
from typing import Any


def clean_segment(segment: str) -> str:
    cleaned = "".join(
        ch if ch.isalnum() or ch in "._-" else "-" for ch in str(segment).strip().lower()
    ).strip("-")
    return cleaned or "_"


def parse_uri_parts(raw_uri: str) -> dict[str, Any]:
    """Split a process URI into canonical operation path, process and action parts."""
    parsed = urllib.parse.urlsplit(str(raw_uri).strip())
    scheme = (parsed.scheme or "proc").lower()
    service = (parsed.netloc or "local").lower()
    segments = [segment for segment in parsed.path.split("/") if segment]
    if parsed.fragment:
        process = "/".join(segments) if segments else "root"
        action = parsed.fragment
    elif len(segments) >= 2:
        process = "/".join(segments[:-1])
        action = segments[-1]
    elif len(segments) == 1:
        process = segments[0]
        action = "run"
    else:
        process = "root"
        action = "run"
    operation_segments = [
        clean_segment(scheme),
        clean_segment(service),
        *(clean_segment(segment) for segment in process.split("/") if segment),
        clean_segment(action),
    ]
    params = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=False))
    return {
        "raw": str(raw_uri).strip(),
        "op_path": "op/" + "/".join(operation_segments),
        "scheme": scheme,
        "service": service,
        "process": process,
        "action": action,
        "params": params,
    }
