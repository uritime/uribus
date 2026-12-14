"""Continuous short- vs long-term traffic, error, and schema-drift audit for UriBus JSONL streams."""
from __future__ import annotations

import time
from collections import Counter
from typing import Any, Iterable, Mapping

from .records import record_time_us, upcast_record

CONTINUOUS_AUDIT_SCHEMA = "uritime.uribus.continuous-audit/v1"


def analyze_stream_fluctuations(
    records: Iterable[Mapping[str, Any]],
    *,
    scope_prefix: str | None = None,
    event_type: str | None = None,
    short_window_seconds: int = 3600,
    long_window_seconds: int = 86400,
    baseline_ratio_alert: float = 2.0,
    storm_share_alert: float = 0.5,
    min_samples: int = 5,
    field_aliases: Mapping[str, str] | None = None,
    state_aliases: Mapping[str, str] | None = None,
    now_us: int | None = None,
) -> dict[str, Any]:
    """Compare short- vs long-term failure rates, URI storms, and schema drift over record streams."""
    ref_us = int(now_us if now_us is not None else time.time() * 1_000_000)
    short_cutoff = ref_us - max(60, int(short_window_seconds)) * 1_000_000
    long_cutoff = ref_us - max(60, int(long_window_seconds)) * 1_000_000

    short_total = 0
    short_failed = 0
    long_total = 0
    long_failed = 0
    short_uris: Counter[str] = Counter()
    drift_counts: Counter[str] = Counter()
    matched = 0

    for raw in records:
        rec = upcast_record(raw, field_aliases=field_aliases, state_aliases=state_aliases)
        rec_scope = str(rec.get("scope_uri") or "")
        if scope_prefix and not rec_scope.startswith(scope_prefix):
            continue
        rec_etype = str(rec.get("event_type") or "")
        if event_type and rec_etype != event_type:
            continue
        at_us = record_time_us(rec)
        if at_us is None or at_us < long_cutoff:
            continue
        matched += 1
        status = str(rec.get("status") or "").lower()
        is_fail = status in {"failed", "canceled", "unknown", "blocked", "error"}
        long_total += 1
        if is_fail:
            long_failed += 1
        if at_us >= short_cutoff:
            short_total += 1
            if is_fail:
                short_failed += 1
            uri_val = str(rec.get("uri_raw") or rec.get("uri") or "unknown")
            short_uris[uri_val] += 1
        for df in rec.get("drift_fields") or ():
            drift_counts[str(df)] += 1

    short_rate = round(short_failed / short_total, 4) if short_total else 0.0
    long_rate = round(long_failed / long_total, 4) if long_total else 0.0
    top_uri, top_cnt = short_uris.most_common(1)[0] if short_uris else ("", 0)
    top_share = round(top_cnt / short_total, 4) if short_total else 0.0

    anomalies: list[dict[str, Any]] = []
    if short_failed >= min_samples and short_rate > max(0.05, long_rate * baseline_ratio_alert):
        anomalies.append({"code": "ERROR_RATE_SPIKE", "short_error_rate": short_rate, "long_error_rate": long_rate})
    if short_total >= min_samples * 2 and top_share >= storm_share_alert:
        anomalies.append({"code": "TRAFFIC_STORM_SURGE", "uri": top_uri, "share": top_share})
    recurring_drift = [{"field": k, "count": v} for k, v in drift_counts.most_common(10) if v >= 2]
    if recurring_drift:
        anomalies.append({"code": "SCHEMA_DRIFT_CLUSTERING", "drift": recurring_drift})
    if long_total >= min_samples * 2 and long_rate > 0.10:
        anomalies.append({"code": "PERSISTENT_LONG_TERM_DEGRADATION", "long_error_rate": long_rate})

    return {
        "schema": CONTINUOUS_AUDIT_SCHEMA,
        "scope_prefix": scope_prefix,
        "event_type": event_type,
        "records_matched": matched,
        "short_window": {"total": short_total, "failed": short_failed, "error_rate": short_rate, "top_uri": top_uri, "top_uri_share": top_share},
        "long_window": {"total": long_total, "failed": long_failed, "error_rate": long_rate},
        "recurring_drift": recurring_drift,
        "anomalies": anomalies,
        "advisory_only": True,
        "grants_authority": False,
    }
