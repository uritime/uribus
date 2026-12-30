# Ticket 056: add-read-only-evidence-metadata-interoperability-view

- **ID**: ticket-056
- **Owner**: antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Implement `src/uribus/evidence_view.py` (`build_evidence_metadata_view`, schema `uritime.uribus.evidence-metadata-view/v1`) directly aligned to Atlas `r6.79` (`EVIDENCE-INTEROPERABILITY.json`): pure stdlib, zero I/O, strict separation of `declared`, `source_tested`, `native_tested`, `unknown_or_not_run`, and `independent_acceptance`, tenant/scope isolation, freshness bounds, ambiguous-mapping detection, and hygiene rejection.

Registered as the 6th closed Draft 2020-12 operation (`proc://uritime-uribus/build-evidence-metadata-view/v1`) in `operations/dockuri.json`.

Preserves `authority: "observation_only_no_execution_grant"`, `grants_execution_authority: false`, `execution_allowed: false`, `auto_import: false`, `acceptance_granted: false`, `production_gate: "HOLD"`.

## Acceptance criteria

- [x] AC-01: `build_evidence_metadata_view` passes all `READY`, tenant-isolation, `HOLD`, fail-closed `FAIL`, hygiene, and determinism tests with 0 skips.
- [x] AC-02: `operations/dockuri.json` passes Draft 2020-12 validation and CoTutorial `29eb3cb` `_classify_output_schema` (`6/6 closed`); `ruff`, `governance-check.sh`, and `wellman check` pass with 0 errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
