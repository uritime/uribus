# Ticket 009: Rename distribution to uribus and pin uritime-urtlog>=0.4.3 for PyPI

- **ID**: ticket-009
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-13

## Goal and scope

Rename the Python distribution from `uritime-uribus` to `uribus`, replace the
PyPI-disallowed `git+https://` direct URL dependency on `uritime-urtlog` with
the PEP 440 pin `uritime-urtlog>=0.4.3`, add `[project.urls]`, and align
`docs/usage.md` and `docs/information/uribus.md` with the `uribus` PyPI name.

## Acceptance criteria

- [x] AC-01: `pyproject.toml` declares `name = "uribus"` and `dependencies = ["uritime-urtlog>=0.4.3"]` (no `git+` URL).
- [x] AC-02: All 26 `uribus` unit tests pass against `uritime-urtlog` 0.4.3.
- [x] AC-03: `./project/governance-check.sh --base origin/main` passes with 0 errors and 0 warnings.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 48/100 |
| Complexity | M |
| Estimated effort | 50 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
