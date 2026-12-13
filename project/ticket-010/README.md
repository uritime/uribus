# Ticket 010: Add goal.yaml and update README for uribus PyPI publication

- **ID**: ticket-010
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-13

## Goal and scope

Add `goal.yaml` for governed PyPI publication (`publish-only` and `pull-request`
modes, `dist/uribus-{version}*`) and update `README.md` to reference `uribus`.

## Acceptance criteria

- [x] AC-01: `goal.yaml` configures `uribus` PyPI publication and `README.md` references `uribus`.
- [x] AC-02: All 26 `uribus` unit tests pass.
- [x] AC-03: `./project/governance-check.sh --base origin/main` passes with 0 errors and 0 warnings.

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
