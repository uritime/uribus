# Ticket 030: Expose URIBus additive module surfaces and harden optional apifit boundary

- **ID**: ticket-030
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-20

## Goal and scope

Expose URIBus additive module surfaces lazily via `uribus.__getattr__` and
`ADDITIVE_MODULES` while keeping `__all__` identical to `urtlog`, add the
offline `tests/apifit/requirements.txt` wheel pin, and guard optional
`apifit.engine` / `apifit.mapping` imports against PEP 420 shadowing.

## Acceptance criteria

- [x] AC-01: Expose `ADDITIVE_MODULES` via lazy `__getattr__` and `__dir__` without modifying `uribus.__all__`.
- [x] AC-02: Pin `apifit==0.4.1` offline in `tests/apifit/requirements.txt` and pass offline + live `apifit` query/parity suites.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 64/100 |
| Complexity | L |
| Estimated effort | 66 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
