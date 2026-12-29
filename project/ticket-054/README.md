# Ticket 054: Close all five DockURI v1 outputSchema contracts and add live Draft 2020-12 tests

- **ID**: ticket-054
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-29

## Goal and scope

Close all five `outputSchema` contracts in `operations/dockuri.json` (`additionalProperties: false`, exact required keys, SHA-256/URI patterns, and non-authority `const` bounds) without modifying `src/uribus/*` or granting execution/import/approval authority, and add live Draft 2020-12 conformance + negative rejection tests in `tests/test_dockuri_manifest.py`.

## Acceptance criteria

- [x] AC-01: `ruff check tests/test_dockuri_manifest.py` passed (`All checks passed!`).
- [x] AC-02: `.venv/bin/pytest -q tests/test_dockuri_manifest.py tests/test_query_api.py tests/test_reference_contract.py tests/test_registry_contract.py tests/test_enterprise_events.py` passed (`50 passed, 8 skipped`), and full `jsonschema.Draft202012Validator` meta + live validation passed for all `5/5` operations (`prepare_query`, `query_request`, `validate_reference`, `check_registry_contract`, `normalize_enterprise_event`).
- [x] AC-03: `./project/governance-check.sh` passed (`GOV-PASS: passed (0 errors, 0 warnings)`), `wellman check` reported `0` errors (`3` pre-existing warnings), and `GOV-PATH-001` diff scan returned `0` matches.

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
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
