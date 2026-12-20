# Ticket 023: URIBus query interface parity checker

- **ID**: ticket-023
- **Owner**: opencode (session uritime-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-19

## Goal and scope

Implement BUS-013 query interface parity checks across Python `query_paths`,
the `uribus query` CLI and optional ApiFit/MCP adapter, including shared
schema/rows and error parity.

## Acceptance criteria

- [ ] AC-01: Checker compares Python, CLI and optional ApiFit results deterministically on JSONL fixtures.
- [ ] AC-02: Unsupported/invalid queries report parity errors consistently.
- [ ] AC-03: New regression tests and the full existing URIBus suite pass; evidence records commands, results and base SHA.

## Session authorization

The user continuation request of 2026-12-19 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
