# Ticket 017: Ignore the local virtual environment and record uribus 0.2.0 in the changelog

- **ID**: ticket-017
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-18

## Goal and scope

Ignore the files that `goal -a` creates in a checkout. Without this, goal 2.2.11
writes each file of `.venv` into `.gitignore` and the governance gate stops the
release. Record the 0.2.0 changes in the changelog.

SESSION_EXECUTION_AUTHORIZATION: the user approved this follow-up on 2026-12-18.

## Acceptance criteria

- [x] AC-01: Git ignores `.venv/` and `.goal_test_report.xml`.
- [x] AC-02: `CHANGELOG.md` describes 0.2.0 and the suite passes.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 40/100 |
| Complexity | M |
| Estimated effort | 43 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
