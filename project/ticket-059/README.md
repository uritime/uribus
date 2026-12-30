# Ticket 059: Add read-only G12 task attribution and receipt correlation verifier

- **ID**: ticket-059
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Implement a pure, stdlib-only, read-only G12 task-attribution and receipt-correlation verifier (`src/uribus/task_attribution.py:correlate_task_attribution`, schema `uritime.uribus.task-attribution/v1`) addressing Atlas `r6.83` `G12-ATTRIBUTION-SOURCE-REVIEW.md` and `QUALIFICATION-PRIORITIES.md` Priority #6, and register it as closed Draft 2020-12 DockURI operation #7 (`proc://uritime-uribus/correlate-task-attribution/v1`) in `operations/dockuri.json`.

- Distinguish `ATTRIBUTED_DIRECT`, `ATTRIBUTED_BY_RECEIPT`, `UNBOUND`, `AMBIGUOUS`, and `invalid` records clearly.
- Join strictly on authoritative keys (`receipt_digest`, `proposal_id`, `dedupe_key`, `event_id`, `command_id`, `causation_id`) — never infer tickets from `run_id`, `pr_number`, `pull_request`, `short_id`, `branch`, or `summary`.
- Enforce scope isolation, hygiene checks, non-authoritative observation-only flags, and zero `$ref` / recursive closure in `operations/dockuri.json`.
- Do not modify `src/uribus/__init__.py` or existing runtime modules.

## Acceptance criteria

- [ ] AC-01: `correlate_task_attribution` passes comprehensive unit tests covering direct attribution, all authoritative receipt join keys, historic 5-event unbound `HOLD` (`valid=True`, `invalid=0`, `unbound=5`), anti-inference, invalid-vs-unbound distinction, conflicts/scope mismatches, tenant isolation, hygiene/authority escalation fail-closed, and empty input.
- [ ] AC-02: `operations/dockuri.json` exposes 7 recursively closed, zero-`$ref` operations validating live `correlate_task_attribution` outputs (`READY` and `HOLD`), with `ruff`, `governance-check.sh`, `wellman check`, and CoTutorial repo-registry discovery clean.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
