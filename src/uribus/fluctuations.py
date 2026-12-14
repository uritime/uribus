"""Continuous short- vs long-term traffic, error, and schema-drift audit for UriBus JSONL streams."""
from __future__ import annotations

import time
from collections import Counter
from typing import Any, Iterable, Mapping

from .records import record_time_us, upcast_record

CONTINUOUS_AUDIT_SCHEMA = "uritime.uribus.continuous-audit/v1"


def _detect_stream_anomalies(
    *,
    short_total: int,
    short_failed: int,
    long_total: int,
    long_failed: int,
    short_rate: float,
    long_rate: float,
    top_uri: str,
    top_share: float,
    short_failed_uris: Counter[str],
    long_failed_uris: Counter[str],
    drift_counts: Counter[str],
    baseline_ratio_alert: float,
    storm_share_alert: float,
    uri_failure_cluster_alert: int,
    uri_concentration_alert: float,
    min_samples: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    anomalies: list[dict[str, Any]] = []
    if short_failed >= min_samples and short_rate > max(0.05, long_rate * baseline_ratio_alert):
        anomalies.append({"code": "ERROR_RATE_SPIKE", "short_error_rate": short_rate, "long_error_rate": long_rate})
    if short_total >= min_samples * 2 and top_share >= storm_share_alert:
        anomalies.append({"code": "TRAFFIC_STORM_SURGE", "uri": top_uri, "share": top_share})
    elif short_total >= min_samples * 2 and top_share >= uri_concentration_alert:
        anomalies.append({"code": "ELEVATED_URI_CONCENTRATION", "uri": top_uri, "share": top_share, "total": short_total})
    clusters = [
        (-cnt, -long_failed_uris[uri], uri)
        for uri, cnt in short_failed_uris.items()
        if cnt >= max(1, int(uri_failure_cluster_alert)) and long_failed_uris[uri] >= cnt
    ]
    for neg_sc, neg_lc, uri in sorted(clusters)[:5]:
        anomalies.append({"code": "PERSISTENT_URI_FAILURE_CLUSTER", "uri": uri, "short_count": -neg_sc, "long_count": -neg_lc})
    recurring_drift = [{"field": k, "count": v} for k, v in drift_counts.most_common(10) if v >= 2]
    if recurring_drift:
        anomalies.append({"code": "SCHEMA_DRIFT_CLUSTERING", "drift": recurring_drift})
    if long_total >= min_samples * 2 and long_rate > 0.10:
        anomalies.append({"code": "PERSISTENT_LONG_TERM_DEGRADATION", "long_error_rate": long_rate})
    return anomalies, recurring_drift


def analyze_stream_fluctuations(
    records: Iterable[Mapping[str, Any]],
    *,
    scope_prefix: str | None = None,
    event_type: str | None = None,
    short_window_seconds: int = 3600,
    long_window_seconds: int = 86400,
    baseline_ratio_alert: float = 2.0,
    storm_share_alert: float = 0.5,
    uri_failure_cluster_alert: int = 25,
    uri_concentration_alert: float = 0.30,
    min_samples: int = 5,
    field_aliases: Mapping[str, str] | None = None,
    state_aliases: Mapping[str, str] | None = None,
    now_us: int | None = None,
) -> dict[str, Any]:
    """Compare short- vs long-term failure rates, URI storms, and schema drift over record streams."""
    ref_us = int(now_us if now_us is not None else time.time() * 1_000_000)
    short_cutoff = ref_us - max(60, int(short_window_seconds)) * 1_000_000
    long_cutoff = ref_us - max(60, int(long_window_seconds)) * 1_000_000

    short_total = short_failed = long_total = long_failed = matched = 0
    short_uris: Counter[str] = Counter()
    short_failed_uris: Counter[str] = Counter()
    long_failed_uris: Counter[str] = Counter()
    drift_counts: Counter[str] = Counter()

    for raw in records:
        rec = upcast_record(raw, field_aliases=field_aliases, state_aliases=state_aliases)
        if scope_prefix and not str(rec.get("scope_uri") or "").startswith(scope_prefix):
            continue
        if event_type and str(rec.get("event_type") or "") != event_type:
            continue
        at_us = record_time_us(rec)
        if at_us is None or at_us < long_cutoff:
            continue
        matched += 1
        status = str(rec.get("status") or "").lower()
        is_fail = status in {"failed", "canceled", "unknown", "blocked", "error"}
        uri_val = str(rec.get("uri_raw") or rec.get("uri") or "unknown")
        long_total += 1
        if is_fail:
            long_failed += 1
            long_failed_uris[uri_val] += 1
        if at_us >= short_cutoff:
            short_total += 1
            short_uris[uri_val] += 1
            if is_fail:
                short_failed += 1
                short_failed_uris[uri_val] += 1
        for df in rec.get("drift_fields") or ():
            drift_counts[str(df)] += 1

    short_rate = round(short_failed / short_total, 4) if short_total else 0.0
    long_rate = round(long_failed / long_total, 4) if long_total else 0.0
    top_uri, top_cnt = short_uris.most_common(1)[0] if short_uris else ("", 0)
    top_share = round(top_cnt / short_total, 4) if short_total else 0.0

    anomalies, recurring_drift = _detect_stream_anomalies(
        short_total=short_total, short_failed=short_failed,
        long_total=long_total, long_failed=long_failed,
        short_rate=short_rate, long_rate=long_rate,
        top_uri=top_uri, top_share=top_share,
        short_failed_uris=short_failed_uris, long_failed_uris=long_failed_uris,
        drift_counts=drift_counts,
        baseline_ratio_alert=baseline_ratio_alert, storm_share_alert=storm_share_alert,
        uri_failure_cluster_alert=uri_failure_cluster_alert,
        uri_concentration_alert=uri_concentration_alert, min_samples=min_samples,
    )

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
