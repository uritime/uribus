# SPDX-License-Identifier: Apache-2.0
"""Tests for uribus.task_attribution read-only G12 task-attribution verifier."""

from __future__ import annotations

import copy
import unittest
from typing import Any

from uribus.task_attribution import (
    AUTHORITATIVE_JOIN_KEYS,
    AUTHORITY,
    TASK_ATTRIBUTION_SCHEMA,
    correlate_task_attribution,
)

DIGEST_A = "sha256:" + ("a" * 64)
DIGEST_B = "sha256:" + ("b" * 64)
SCOPE_ATLAS = "tenant:acme/proj:atlas"
SCOPE_FOREIGN = "tenant:foreign/proj:private"


def _assert_non_authoritative(view: dict[str, Any]) -> None:
    assert view["schema"] == TASK_ATTRIBUTION_SCHEMA
    assert view["authority"] == AUTHORITY
    assert view["grants_execution_authority"] is False
    assert view["execution_allowed"] is False
    assert view["auto_import"] is False
    assert view["acceptance_granted"] is False
    assert view["production_gate"] == "HOLD"
    assert view["heuristic_inference_used"] is False


class TaskAttributionTests(unittest.TestCase):
    def test_direct_attribution_ready_and_order_independent(self) -> None:
        records = [
            {
                "event_id": "evt-002",
                "command_id": "cmd-002",
                "parent_event_id": "evt-001",
                "causation_id": "cause-002",
                "scope": SCOPE_ATLAS,
                "ticket": "ticket-056",
            },
            {
                "event_id": "evt-001",
                "scope": SCOPE_ATLAS,
                "metadata": {"ticket_id": "uritime/uribus#ticket-058"},
            },
            {
                "command_id": "cmd-003",
                "scope": SCOPE_ATLAS,
                "canonical": {"ticket_id": "PLF-1234"},
            },
        ]
        first = correlate_task_attribution(records, allowed_scopes=[SCOPE_ATLAS])
        second = correlate_task_attribution(
            list(reversed(copy.deepcopy(records))),
            allowed_scopes=[SCOPE_ATLAS],
        )
        self.assertEqual(first, second)
        _assert_non_authoritative(first)
        self.assertIs(first["valid"], True)
        self.assertEqual(first["status"], "READY")
        self.assertEqual(first["record_count"], 3)
        self.assertEqual(first["attributed_count"], 3)
        self.assertEqual(first["attribution_ratio"], 1.0)
        self.assertIsNone(first["first_unattributed_record_id"])
        self.assertEqual(first["findings"], [])
        self.assertEqual(
            first["counts_by_status"],
            {
                "attributed_direct": 3,
                "attributed_by_receipt": 0,
                "unbound": 0,
                "ambiguous": 0,
                "invalid": 0,
            },
        )
        self.assertEqual(
            [e["record_id"] for e in first["entries"]],
            ["cmd-003", "evt-001", "evt-002"],
        )

    def test_receipt_correlation_all_authoritative_join_keys_and_corroboration(self) -> None:
        receipt_values = {
            "receipt_digest": DIGEST_A,
            "proposal_id": "prop-101",
            "dedupe_key": "dedupe-202",
            "event_id": "evt-303",
            "command_id": "cmd-404",
            "causation_id": "cause-505",
        }
        self.assertEqual(set(receipt_values), set(AUTHORITATIVE_JOIN_KEYS))

        for key_name, key_val in receipt_values.items():
            rec: dict[str, Any] = {
                "event_id": key_val if key_name == "event_id" else f"evt-for-{key_name}",
                "scope": SCOPE_ATLAS,
            }
            if key_name == "command_id":
                rec["command_id"] = key_val
            elif key_name == "causation_id":
                rec["causation_id"] = key_val
            elif key_name == "receipt_digest":
                rec["receipt"] = {"digest": key_val}
            elif key_name == "proposal_id":
                rec["metadata"] = {"proposal_id": key_val}
            elif key_name == "dedupe_key":
                rec["metadata"] = {"dedupe_key": key_val}

            receipt = {
                "ticket_id": "ticket-059",
                "scope": SCOPE_ATLAS,
                key_name: key_val,
            }
            view = correlate_task_attribution([rec], [receipt], allowed_scopes=[SCOPE_ATLAS])
            _assert_non_authoritative(view)
            self.assertEqual(view["status"], "READY", key_name)
            self.assertIs(view["valid"], True, key_name)
            self.assertEqual(view["counts_by_status"]["attributed_by_receipt"], 1, key_name)
            entry = view["entries"][0]
            self.assertEqual(entry["attribution_status"], "ATTRIBUTED_BY_RECEIPT", key_name)
            self.assertEqual(entry["attribution_source"], "receipt", key_name)
            self.assertEqual(entry["ticket_id"], "ticket-059", key_name)
            self.assertEqual(entry["matched_join_keys"], [key_name], key_name)
            self.assertEqual(entry["matched_receipt_count"], 1, key_name)

        # Direct ticket corroborated by receipt sharing two join keys counts once.
        corroborated = correlate_task_attribution(
            [
                {
                    "event_id": "evt-corr",
                    "scope": SCOPE_ATLAS,
                    "ticket_id": "ticket-059",
                    "proposal_id": "prop-shared",
                    "dedupe_key": "dedupe-shared",
                }
            ],
            [
                {
                    "assigned_ticket_id": "ticket-059",
                    "scope": SCOPE_ATLAS,
                    "proposal": "prop-shared",
                    "dedupe": "dedupe-shared",
                }
            ],
        )
        self.assertEqual(corroborated["status"], "READY")
        self.assertEqual(corroborated["counts_by_status"]["attributed_direct"], 1)
        self.assertEqual(corroborated["entries"][0]["attribution_source"], "direct_and_receipt")
        self.assertEqual(
            corroborated["entries"][0]["matched_join_keys"],
            ["dedupe_key", "proposal_id"],
        )
        self.assertEqual(corroborated["entries"][0]["matched_receipt_count"], 1)

    def test_historic_five_event_replay_unbound_hold_valid(self) -> None:
        records = [
            {
                "event_id": f"evt-replay-00{idx}",
                "command_id": f"cmd-replay-00{idx}",
                "parent_event_id": f"evt-replay-00{idx - 1}" if idx > 1 else None,
                "causation_id": f"cause-replay-00{idx}",
                "scope": SCOPE_ATLAS,
            }
            for idx in range(1, 6)
        ]
        view = correlate_task_attribution(records, [], allowed_scopes=[SCOPE_ATLAS])
        _assert_non_authoritative(view)
        self.assertEqual(view["status"], "HOLD")
        self.assertIs(view["valid"], True)
        self.assertEqual(view["record_count"], 5)
        self.assertEqual(view["attributed_count"], 0)
        self.assertEqual(view["attribution_ratio"], 0.0)
        self.assertEqual(view["counts_by_status"]["unbound"], 5)
        self.assertEqual(view["counts_by_status"]["invalid"], 0)
        self.assertEqual(view["first_unattributed_record_id"], "evt-replay-001")
        self.assertEqual(view["findings"], ["UNBOUND_RECORD"])

    def test_anti_inference_rejects_run_id_pr_short_id_and_summary(self) -> None:
        record = {
            "event_id": "evt-no-link",
            "run_id": "run-ticket-056",
            "pr_number": 68,
            "pull_request": "#68",
            "short_id": "056",
            "branch": "ticket/056-demo",
            "summary": "ticket-056 PR-68 RUN-99",
            "scope": SCOPE_ATLAS,
        }
        receipt_without_join_key = {
            "ticket_id": "ticket-056",
            "run_id": "run-ticket-056",
            "pr_number": 68,
            "short_id": "056",
            "scope": SCOPE_ATLAS,
        }
        view_unbound = correlate_task_attribution([record], [])
        _assert_non_authoritative(view_unbound)
        self.assertEqual(view_unbound["status"], "HOLD")
        self.assertIs(view_unbound["valid"], True)
        self.assertEqual(view_unbound["counts_by_status"]["unbound"], 1)
        self.assertIsNone(view_unbound["entries"][0]["ticket_id"])

        view_bad_receipt = correlate_task_attribution([record], [receipt_without_join_key])
        _assert_non_authoritative(view_bad_receipt)
        self.assertEqual(view_bad_receipt["status"], "FAIL")
        self.assertIs(view_bad_receipt["valid"], False)
        self.assertEqual(view_bad_receipt["invalid_receipt_count"], 1)
        self.assertIn("INVALID_RECEIPT", view_bad_receipt["findings"])
        self.assertIsNone(view_bad_receipt["entries"][0]["ticket_id"])

    def test_invalid_vs_unbound_distinction(self) -> None:
        for bad_ticket in ("123", "#68", "PR-68", "RUN-123", "run-056", "t1", 123):
            view = correlate_task_attribution(
                [{"event_id": "evt-bad", "ticket_id": bad_ticket}]
            )
            _assert_non_authoritative(view)
            self.assertEqual(view["status"], "FAIL", repr(bad_ticket))
            self.assertIs(view["valid"], False, repr(bad_ticket))
            self.assertEqual(view["counts_by_status"]["invalid"], 1, repr(bad_ticket))
            self.assertIn("INVALID_TICKET_FORMAT", view["findings"], repr(bad_ticket))

        no_id = correlate_task_attribution([{"ticket_id": "ticket-059"}])
        self.assertEqual(no_id["status"], "FAIL")
        self.assertIn("MISSING_RECORD_IDENTITY", no_id["findings"])

        bad_digest = correlate_task_attribution(
            [{"event_id": "evt-d", "receipt_digest": "md5:deadbeef"}]
        )
        self.assertEqual(bad_digest["status"], "FAIL")
        self.assertIn("INVALID_RECEIPT_DIGEST", bad_digest["findings"])

        non_mapping = correlate_task_attribution(["not-a-mapping"])  # type: ignore[list-item]
        self.assertEqual(non_mapping["status"], "FAIL")
        self.assertIn("RECORD_NOT_MAPPING", non_mapping["findings"])

        self.assertEqual(correlate_task_attribution("bad")["status"], "FAIL")  # type: ignore[arg-type]
        self.assertEqual(correlate_task_attribution([], "bad")["status"], "FAIL")  # type: ignore[arg-type]
        self.assertEqual(
            correlate_task_attribution([], allowed_scopes="bad")["status"],  # type: ignore[arg-type]
            "FAIL",
        )

    def test_conflict_and_scope_mismatch_are_ambiguous(self) -> None:
        direct_vs_receipt = correlate_task_attribution(
            [{"event_id": "evt-c1", "ticket_id": "ticket-001", "proposal_id": "p1"}],
            [{"ticket_id": "ticket-002", "proposal_id": "p1"}],
        )
        self.assertEqual(direct_vs_receipt["status"], "HOLD")
        self.assertIs(direct_vs_receipt["valid"], False)
        self.assertEqual(direct_vs_receipt["counts_by_status"]["ambiguous"], 1)
        self.assertIn("CONFLICTING_TICKET_ATTRIBUTION", direct_vs_receipt["findings"])
        self.assertIsNone(direct_vs_receipt["entries"][0]["ticket_id"])
        self.assertEqual(direct_vs_receipt["entries"][0]["attribution_source"], "conflict")

        multi_receipt = correlate_task_attribution(
            [{"event_id": "evt-c2", "proposal_id": "p2", "dedupe_key": "d2"}],
            [
                {"ticket_id": "ticket-001", "proposal_id": "p2"},
                {"ticket_id": "ticket-002", "dedupe_key": "d2"},
            ],
        )
        self.assertEqual(multi_receipt["status"], "HOLD")
        self.assertIs(multi_receipt["valid"], False)
        self.assertEqual(multi_receipt["counts_by_status"]["ambiguous"], 1)
        self.assertIn("CONFLICTING_TICKET_ATTRIBUTION", multi_receipt["findings"])

        direct_alias_conflict = correlate_task_attribution(
            [
                {
                    "event_id": "evt-c3",
                    "ticket": "ticket-001",
                    "metadata": {"ticket_id": "ticket-002"},
                }
            ]
        )
        self.assertEqual(direct_alias_conflict["status"], "HOLD")
        self.assertIs(direct_alias_conflict["valid"], False)
        self.assertEqual(direct_alias_conflict["counts_by_status"]["ambiguous"], 1)
        self.assertIn("CONFLICTING_TICKET_ATTRIBUTION", direct_alias_conflict["findings"])

        scope_mismatch = correlate_task_attribution(
            [{"event_id": "evt-c4", "scope": SCOPE_ATLAS, "receipt_digest": DIGEST_B}],
            [{"ticket_id": "ticket-059", "scope": SCOPE_FOREIGN, "receipt_digest": DIGEST_B}],
        )
        self.assertEqual(scope_mismatch["status"], "HOLD")
        self.assertIs(scope_mismatch["valid"], False)
        self.assertEqual(scope_mismatch["counts_by_status"]["ambiguous"], 1)
        self.assertIn("SCOPE_MISMATCH_RECEIPT", scope_mismatch["findings"])

    def test_tenant_isolation_excludes_foreign_records_and_receipts(self) -> None:
        view = correlate_task_attribution(
            [
                {"event_id": "evt-in", "scope": SCOPE_ATLAS, "proposal_id": "p-shared"},
                {"event_id": "evt-foreign", "scope": SCOPE_FOREIGN, "ticket_id": "ticket-999"},
                {"event_id": "evt-unscoped", "ticket_id": "ticket-888"},
            ],
            [
                {"ticket_id": "ticket-777", "scope": SCOPE_FOREIGN, "proposal_id": "p-shared"},
                {"ticket_id": "ticket-666", "proposal_id": "p-shared"},
            ],
            allowed_scopes=[SCOPE_ATLAS],
        )
        _assert_non_authoritative(view)
        self.assertEqual(view["status"], "HOLD")
        self.assertIs(view["valid"], True)
        self.assertEqual(view["excluded_scope_count"], 2)
        self.assertEqual(view["receipt_count"], 0)
        self.assertEqual(view["record_count"], 1)
        self.assertEqual(view["counts_by_status"]["unbound"], 1)
        self.assertNotIn("evt-foreign", str(view["entries"]))
        self.assertNotIn("ticket-777", str(view))
        self.assertNotIn("ticket-666", str(view))

    def test_hygiene_and_authority_escalation_fail_closed_without_leak(self) -> None:
        secret_tok = "s" + "k-" + ("Z" * 24)
        host_path = "/h" + "ome/alice/private.db"
        for bad in (
            {"event_id": "evt-h1", "note": secret_tok},
            {"event_id": "evt-h2", "note": host_path},
            {"event_id": "evt-h3", "raw_bytes": b"bin"},
            {"event_id": "evt-h4", "api_token": "x"},
        ):
            view = correlate_task_attribution([bad])
            _assert_non_authoritative(view)
            self.assertEqual(view["status"], "FAIL")
            self.assertIs(view["valid"], False)
            self.assertIn("HYGIENE_VIOLATION", view["findings"])
            self.assertNotIn(secret_tok, str(view))
            self.assertNotIn(host_path, str(view))

        for bad in (
            {"event_id": "evt-a1", "grants_execution_authority": True},
            {"event_id": "evt-a2", "execution_allowed": True},
            {"event_id": "evt-a3", "acceptance_granted": True},
            {"event_id": "evt-a4", "authority": "full_admin"},
        ):
            view = correlate_task_attribution([bad])
            _assert_non_authoritative(view)
            self.assertEqual(view["status"], "FAIL")
            self.assertIs(view["valid"], False)
            self.assertIn("AUTHORITY_ESCALATION_FORBIDDEN", view["findings"])

    def test_empty_records_hold_invalid_with_none_ratio(self) -> None:
        view = correlate_task_attribution([])
        _assert_non_authoritative(view)
        self.assertEqual(view["status"], "HOLD")
        self.assertIs(view["valid"], False)
        self.assertEqual(view["record_count"], 0)
        self.assertIsNone(view["attribution_ratio"])
        self.assertIsNone(view["first_unattributed_record_id"])


if __name__ == "__main__":
    unittest.main()
