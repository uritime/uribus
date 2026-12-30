# SPDX-License-Identifier: Apache-2.0
"""Tests for uribus.evidence_view read-only evidence metadata interoperability view."""

from __future__ import annotations

import copy
import unittest
from typing import Any

from uribus.evidence_view import (
    AUTHORITY,
    EVIDENCE_VIEW_SCHEMA,
    build_evidence_metadata_view,
)

REV_A = "a" * 40
REV_B = "b" * 40
DIGEST_A = "sha256:" + ("c" * 64)


def _record(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "source_identity": "uritime/uribus",
        "schema_version": "uritime.uribus.evidence-metadata/v1",
        "uri_namespace": "proc://uritime-uribus/query-request/v1",
        "observed_revision": REV_A,
        "scope": "tenant:acme/proj:atlas",
        "qualification_state": "source_tested",
        "observed_at": "2026-12-30T08:30:00Z",
        "evidence_digest": DIGEST_A,
        "missing_capabilities": [],
    }
    base.update(overrides)
    return base


def _assert_non_authoritative(view: dict[str, Any]) -> None:
    assert view["schema"] == EVIDENCE_VIEW_SCHEMA
    assert view["authority"] == AUTHORITY
    assert view["grants_execution_authority"] is False
    assert view["execution_allowed"] is False
    assert view["auto_import"] is False
    assert view["acceptance_granted"] is False
    assert view["production_gate"] == "HOLD"


class EvidenceMetadataViewTests(unittest.TestCase):
    def test_ready_view_separates_states_and_is_order_independent(self) -> None:
        records = [
            _record(
                source_identity="wellmanifest/registry",
                uri_namespace="urn:wellmanifest:registry:v1",
                qualification_state="declared",
            ),
            _record(
                source_identity="uritime/uribus",
                uri_namespace="proc://uritime-uribus/prepare-query/v1",
                qualification_state="source_tested",
            ),
            _record(
                source_identity="uritime/urtlog",
                uri_namespace="proc://uritime-urtlog/read/v1",
                qualification_state="native_tested",
            ),
            _record(
                source_identity="wellmanifest/uriprocess",
                uri_namespace="urn:wellmanifest:uriprocess:ur-01",
                qualification_state="independent_acceptance",
                producer="agent:writer",
                independent_verifier="agent:independent-reviewer",
            ),
        ]
        first = build_evidence_metadata_view(
            records,
            allowed_scopes=["tenant:acme/proj:atlas"],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        second = build_evidence_metadata_view(
            list(reversed(copy.deepcopy(records))),
            allowed_scopes=["tenant:acme/proj:atlas"],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        self.assertEqual(first, second)
        _assert_non_authoritative(first)
        self.assertIs(first["valid"], True)
        self.assertEqual(first["status"], "READY")
        self.assertEqual(first["entry_count"], 4)
        self.assertEqual(first["excluded_scope_count"], 0)
        self.assertEqual(
            first["counts_by_state"],
            {
                "declared": 1,
                "source_tested": 1,
                "native_tested": 1,
                "unknown_or_not_run": 0,
                "independent_acceptance": 1,
            },
        )
        self.assertEqual(
            first["counts_by_freshness"],
            {"fresh": 4, "stale": 0, "unknown": 0},
        )
        self.assertEqual(first["findings"], [])

    def test_tenant_isolation_excludes_foreign_scope_without_leak(self) -> None:
        foreign = _record(
            source_identity="secret-foreign-repo",
            scope="tenant:foreign/proj:private",
            uri_namespace="proc://foreign/op/v1",
        )
        view = build_evidence_metadata_view(
            [_record(), foreign],
            allowed_scopes=["tenant:acme/proj:atlas"],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        _assert_non_authoritative(view)
        self.assertEqual(view["status"], "READY")
        self.assertEqual(view["entry_count"], 1)
        self.assertEqual(view["excluded_scope_count"], 1)
        self.assertNotIn("secret-foreign-repo", str(view["entries"]))

    def test_hold_states_for_unknown_stale_ambiguous_missing_and_empty(self) -> None:
        empty = build_evidence_metadata_view([])
        self.assertEqual(empty["status"], "HOLD")
        self.assertIs(empty["valid"], False)

        unknown = build_evidence_metadata_view(
            [_record(qualification_state="unknown_or_not_run")],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        self.assertEqual(unknown["status"], "HOLD")
        self.assertIs(unknown["valid"], True)

        stale = build_evidence_metadata_view(
            [_record(observed_at="2026-12-29T00:00:00Z")],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        self.assertEqual(stale["status"], "HOLD")
        self.assertIn("STALE_EVIDENCE", stale["findings"])
        self.assertEqual(stale["counts_by_freshness"]["stale"], 1)

        missing_ts = build_evidence_metadata_view(
            [_record(observed_at=None)],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        self.assertEqual(missing_ts["status"], "HOLD")
        self.assertIn("FRESHNESS_UNKNOWN", missing_ts["findings"])

        missing_rev = build_evidence_metadata_view(
            [_record(observed_revision=None, qualification_state="declared")],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        self.assertEqual(missing_rev["status"], "HOLD")
        self.assertIn("MISSING_REVISION", missing_rev["findings"])

        caps = build_evidence_metadata_view(
            [_record(missing_capabilities=["mcp_streaming"])],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        self.assertEqual(caps["status"], "HOLD")
        self.assertEqual(caps["missing_capabilities"], ["mcp_streaming"])

        ambiguous = build_evidence_metadata_view(
            [_record(observed_revision=REV_A), _record(observed_revision=REV_B)],
            as_of="2026-12-30T09:00:00Z",
            max_age_hours=2.0,
        )
        self.assertEqual(ambiguous["status"], "HOLD")
        self.assertIn("AMBIGUOUS_MAPPING", ambiguous["findings"])
        self.assertEqual(
            ambiguous["ambiguous_mappings"],
            ["uritime/uribus::proc://uritime-uribus/query-request/v1"],
        )

    def test_fail_closed_authority_acceptance_and_validation_checks(self) -> None:
        self.assertEqual(build_evidence_metadata_view("not-a-list")["status"], "FAIL")
        self.assertEqual(build_evidence_metadata_view(["bad-entry"])["status"], "FAIL")

        for extra in (
            {"grants_execution_authority": True},
            {"execution_allowed": True},
            {"acceptance_granted": True},
            {"authority": "full_admin"},
        ):
            view = build_evidence_metadata_view([_record(**extra)])
            _assert_non_authoritative(view)
            self.assertEqual(view["status"], "FAIL")
            self.assertIs(view["valid"], False)
            self.assertIn("AUTHORITY_ESCALATION_FORBIDDEN", view["findings"])

        self_verified = build_evidence_metadata_view(
            [
                _record(
                    qualification_state="independent_acceptance",
                    producer="agent:same",
                    independent_verifier="agent:same",
                )
            ]
        )
        self.assertEqual(self_verified["status"], "FAIL")
        self.assertIn("UNVERIFIED_ACCEPTANCE_CLAIM", self_verified["findings"])
        self.assertEqual(self_verified["counts_by_state"]["unknown_or_not_run"], 1)

        unpinned = build_evidence_metadata_view(
            [_record(observed_revision=None, qualification_state="native_tested")]
        )
        self.assertEqual(unpinned["status"], "FAIL")
        self.assertIn("UNPINNED_TEST_CLAIM", unpinned["findings"])

        bad_uri = build_evidence_metadata_view([_record(uri_namespace="not a uri")])
        self.assertEqual(bad_uri["status"], "FAIL")
        self.assertIn("INVALID_URI_NAMESPACE", bad_uri["findings"])

        bad_rev = build_evidence_metadata_view([_record(observed_revision="HEAD")])
        self.assertEqual(bad_rev["status"], "FAIL")
        self.assertIn("INVALID_REVISION", bad_rev["findings"])

    def test_hygiene_violations_fail_closed_without_echoing_payload(self) -> None:
        secret_tok = "s" + "k-" + ("A" * 24)
        host_path = "/h" + "ome/alice/private.db"
        for bad in (
            _record(note=secret_tok),
            _record(note=host_path),
            _record(raw_bytes=b"binary"),
            _record(api_token="x"),
        ):
            view = build_evidence_metadata_view([bad])
            _assert_non_authoritative(view)
            self.assertEqual(view["status"], "FAIL")
            self.assertIs(view["valid"], False)
            self.assertIn("HYGIENE_VIOLATION", view["findings"])
            self.assertNotIn(secret_tok, str(view))
            self.assertNotIn(host_path, str(view))


if __name__ == "__main__":
    unittest.main()
