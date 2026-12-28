# Ticket 051: Add shared offline ApiFit test profile runner and Atlas r6.41 P01 readback

- **ID**: ticket-051
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

Provide a fail-closed, stdlib-only shared offline test profile runner
(`tests/apifit/run_shared_profile.py`) that executes the full `uritime/uribus`
test suite including the 8 optional `tests/test_query_api.py` cases with zero
skipped tests when `urtlog`, `apifit`, and `jsonschema` are supplied via
explicit CLI flags or environment variables (no hardcoded host paths), plus
unit tests (`tests/test_apifit_shared_profile.py`) and the governed Atlas r6.41
P01 cross-repo readback deliverable under `docs/analysis/`.

Disjoint from concurrent `ticket-050` (`pyproject.toml`,
`src/uribus/query_api.py`, `tests/test_query_api.py`). `executionAuthority:
false`, `acceptanceGranted: false`, `productionGate: HOLD`.

## Acceptance criteria

- [x] AC-01: `tests/apifit/run_shared_profile.py` contains no machine-local paths, fails closed (`exit 2`) when required modules are missing or any test is skipped/failed/errored, and reports `executionAuthority: false` and `acceptanceGranted: false`.
- [x] AC-02: Shared offline profile full run passes with `0 skipped`, `0 failed`, `0 errors` (`209 passed, 39 subtests passed`, `apifit_surface_available: true`).
- [x] AC-03: Default CI profile without `apifit` stays green with the exact 8 optional skips (`201 passed, 8 skipped, 39 subtests passed`).
- [x] AC-04: Governed `wellmanifest/docs` analysis report and JSON attachment record exact readback evidence for Atlas r6.41 `P01–P05` and pass `wellman check`, `governance-check.sh`, and `check.py --deliverable`.
- [ ] AC-05: PR CI checks pass and independent Validator approves and merges `ticket-051`.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 56/100 |
| Complexity | M |
| Estimated effort | 60 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
