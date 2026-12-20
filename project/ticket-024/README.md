# Ticket 024: URIBus CQRS command query event contract tests

- **ID**: ticket-024
- **Owner**: opencode (session uritime-audit-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-20

## Goal and scope

Add contract tests for BUS-003 CQRS separation: queries have no effects;
plan-only commands emit only intent; normal commands emit linked PLAN/LOG
events.

## Acceptance criteria

- [ ] AC-01: Query tool annotations are read-only and Python/CLI/ApiFit query paths do not modify input JSONL files.
- [ ] AC-02: Plan-only command emits intent without invoking handler; normal command emits linked PLAN/LOG pair and preserves chain verification.
- [ ] AC-03: New contract tests and the full existing URIBus suite pass; evidence records commands, results and base SHA.

## Session authorization

The user continuation request of 2026-12-19 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
