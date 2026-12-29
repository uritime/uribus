# Ticket 053: Add read-only DockURI catalog manifest for URI Bus query and contract helpers

- **ID**: ticket-053
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: VALIDATION
- **Created**: 2026-12-29

## Goal and scope

Add `operations/dockuri.json` (`wellmanifest.dockuri/manifest/v1`,
`catalog_only_no_execution_grant`, `grants_execution_authority: false`)
declaring 5 pure/read-only URI Bus operations (`prepare_query`, `query_request`,
`validate_reference`, `check_registry_contract`, `normalize_enterprise_event`)
plus zero-skip tests in `tests/test_dockuri_manifest.py`.

## Acceptance criteria

- [x] AC-01: `operations/dockuri.json` declares 5 unique closed pure/read-only operations with `grants_execution_authority: false`.
- [x] AC-02: `tests/test_dockuri_manifest.py` verifies strict JSON, secret-freedom, parameter-name parity, callable resolution, and smoke `validate_reference`.
- [x] AC-03: `ruff check`, targeted `pytest`, and `./project/governance-check.sh` pass cleanly.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
