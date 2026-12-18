"""Loopback-only HTTP client for live UriBus procedure calls and scope standards."""
from __future__ import annotations

from http.client import HTTPConnection, HTTPException
import ipaddress
import json
import math
from typing import Any, Mapping
from urllib.parse import urlsplit

DEFAULT_URIBUS_API_URL = "http://127.0.0.1:18799"
_MAX_RESPONSE_BYTES = 1024 * 1024


def validate_loopback_api_url(api_url: str) -> str:
    """Validate and canonicalize a plain loopback HTTP URL."""
    if not isinstance(api_url, str) or not api_url.strip():
        raise ValueError("api_url must be a non-empty string")
    parsed = urlsplit(api_url.strip())
    if (
        parsed.scheme != "http"
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or parsed.query
        or parsed.hostname is None
    ):
        raise ValueError(f"api_url must be a plain loopback HTTP URL: {api_url}")
    if parsed.port == 0:
        raise ValueError(f"api_url port must be 1..65535: {api_url}")
    port = 80 if parsed.port is None else int(parsed.port)
    if not 1 <= port <= 65535:
        raise ValueError(f"api_url port out of range: {api_url}")
    raw_host = parsed.hostname.strip().lower()
    connect_host = "127.0.0.1" if raw_host == "localhost" else raw_host
    try:
        addr = ipaddress.ip_address(connect_host)
    except ValueError as exc:
        raise ValueError(f"api_url host must be loopback IP or localhost: {api_url}") from exc
    if not addr.is_loopback:
        raise ValueError(f"non-loopback api_url refused: {api_url}")
    authority = f"[{connect_host}]" if ":" in connect_host else connect_host
    return f"http://{authority}:{port}{parsed.path.rstrip('/')}"


def call_uribus_procedure(
    api_url: str,
    uri: str,
    arguments: Mapping[str, Any] | None = None,
    *,
    principal: str = "uribus:cli",
    roles: str = "assistant,ops",
    clearance: str = "internal",
    timeout_seconds: float = 15.0,
    tenant: str | None = None,
    idempotency_key: str | None = None,
    plan_only: bool = False,
) -> dict[str, Any]:
    """Invoke a UriBus procedure over direct loopback HTTP without proxies or redirects.

    ``tenant``, ``idempotency_key`` and ``plan_only`` follow the
    ``wellmanifest/uribus`` call request and are sent only when provided.
    """
    if isinstance(timeout_seconds, bool) or not math.isfinite(float(timeout_seconds)) or float(timeout_seconds) <= 0:
        raise ValueError("timeout_seconds must be positive and finite")
    canonical = validate_loopback_api_url(api_url)
    parsed = urlsplit(canonical)
    if arguments is not None and not isinstance(arguments, Mapping) and arguments != ():
        raise ValueError("arguments must be a mapping")
    request: dict[str, Any] = {"uri": str(uri), "arguments": dict(arguments or {})}
    if tenant:
        request["tenant"] = str(tenant)
    if idempotency_key:
        request["idempotency_key"] = str(idempotency_key)
    if plan_only:
        request["plan_only"] = True
    body = json.dumps(request, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Urtlog-Principal": str(principal or "uribus:cli"),
        "X-Urtlog-Roles": str(roles or "assistant,ops"),
        "X-Urtlog-Clearance": str(clearance or "internal"),
    }
    conn = HTTPConnection(parsed.hostname or "127.0.0.1", parsed.port or 80, timeout=float(timeout_seconds))
    try:
        conn.request("POST", f"{parsed.path.rstrip('/')}/v1/uribus/call", body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read(_MAX_RESPONSE_BYTES + 1)
    except HTTPException as exc:
        raise RuntimeError(f"HTTP error calling {uri}: {exc}") from exc
    except OSError as exc:
        raise RuntimeError(f"UriBus is not reachable at {canonical}: {exc}") from exc
    finally:
        conn.close()
    if len(raw) > _MAX_RESPONSE_BYTES:
        raise RuntimeError(f"UriBus response exceeded 1 MiB for {uri}")
    if resp.status != 200:
        raise RuntimeError(f"UriBus HTTP {resp.status} for {uri}: {raw.decode('utf-8', errors='replace')[:240]}")
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"UriBus response for {uri} must be a JSON object")
    if payload.get("ok") is False:
        raise RuntimeError(f"UriBus rejected {uri}: {payload.get('error') or payload}")
    return payload
