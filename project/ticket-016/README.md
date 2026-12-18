# Ticket 016: Fix TUI, SQL, stream and CLI defects and release uribus 0.2.0

- **ID**: ticket-016
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-18

## Goal and scope

Repair the defects found in an audit of uribus 0.1.0 and prepare version 0.2.0.
The TUI stopped with `UnboundLocalError` at start, SQL literals with non-ASCII
letters never matched, and a rejected record could destroy a JSONL stream.

SESSION_EXECUTION_AUTHORIZATION: the user asked to develop and test uribus and to
update it on PyPI through `goal -a` (2026-12-18).

## Acceptance criteria

- [x] AC-01: The TUI starts, tails new files and quits in a real pseudo-terminal.
- [x] AC-02: Every reproduced query, stream and client defect has a regression test.
- [x] AC-03: The complete suite passes and the metadata carries version 0.2.0.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 76/100 |
| Complexity | L |
| Estimated effort | 96 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
