# Ticket 003: Expose the shared reference normalizer

- **ID**: ticket-003
- **Owner**: agent:opencode
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-12

## Goal and scope

Expose the record builder's reference normalizer as `uribus.record_builder.normalize_ref`
so cotutorial can adopt it without importing a private symbol. Keep
`_normalize_ref` as a compatibility alias.

## Acceptance criteria

- [x] AC-01: `normalize_ref` is public and used by `build_record`.
- [x] AC-02: `_normalize_ref` remains as a compatibility alias.
- [x] AC-03: Tests cover the public function and the full suite passes.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
