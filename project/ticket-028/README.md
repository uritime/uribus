# Ticket 028: URIBus shared golden contract validation

- **ID**: ticket-028
- **Owner**: opencode (session uritime-followup-20261220)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-20

## Goal and scope

Add the shared golden contract fixture to URIBus and validate `record_builder`
against LOG/PLAN records, identifier/status/error metadata with a self-contained
test (no skip path).

## Acceptance criteria

- [x] AC-01: Fixture is present with versioned schema, identifiers, LOG/PLAN records, statuses and errors.
- [x] AC-02: Test validates `record_builder.build_record` reproduces each golden DSL record exactly and checks metadata consistency.
- [x] AC-03: Targeted and full URIBus suite pass; governance gate passes and evidence records base SHA and results.

## Session authorization

The user continuation request of 2026-12-19/20 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized beyond the governed PR workflow.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
