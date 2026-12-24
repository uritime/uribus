# Ticket 039: Add typed plan priority, gap and evidence events

- **ID**: ticket-039
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-24

## Goal and scope

Scope task `uritime/uribus/tc-06`: extend the existing event integration with typed plan priority, gap and
evidence events, without a second bus.

## Acceptance criteria

- [x] AC-01: Replaying a stream, or a page after a crash, applies no event twice.
- [x] AC-02: A wrong revision never closes a gap.
- [x] AC-03: Payloads are closed and refuse credential-like values and multi-line text.
- [x] AC-04: More than 1000 events pass through the real JSONL file and cursor in pages.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 60/100 |
| Complexity | L |
| Estimated effort | 61 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
