# Ticket 043: Persist PlanProjection snapshot atomically with subscription cursor (tc-06)

- **ID**: ticket-043
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-26

## Goal and scope

Scope task `uritime/uribus/tc-06` (r6.4 separate-process restart finding on #47):
persist `PlanProjection` snapshot atomically alongside `DurableSubscriptionStore`'s cursor in the
existing SQLite database, without creating a second bus or cursor store.

## Acceptance criteria

- [x] AC-01: `ack_with_state` updates `subscription_cursors` and `subscription_state` in a single SQLite transaction; `rewind` clears stale snapshot state atomically.
- [x] AC-02: `restore_plan_projection` fails closed on missing snapshot (when `acked_position >= 0`), cursor mismatch, scope mismatch, corrupt JSON, or tampered state/event records.
- [x] AC-03: Separate-process restart test replays 1503 events across two Python processes and matches single-pass projection state exactly.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 54 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
