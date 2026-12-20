# Ticket 020: URIBus async bridge over the shared semantic core

- **ID**: ticket-020
- **Owner**: opencode (session uritime-audit-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-19

## Goal and scope

Implement BUS-011 async/sync parity with one semantic core: the async bridge
delegates calls to the existing `UriBus.call`, never duplicates routing or
idempotency, avoids blocking the event loop, propagates cancellation and
supports bounded concurrency and graceful shutdown.

## Acceptance criteria

- [ ] AC-01: Async call returns the same receipt as the synchronous core with bounded concurrency and a non-blocking event loop.
- [ ] AC-02: Cancellation propagates; shutdown rejects new calls and waits for in-flight calls with timeout support.
- [ ] AC-03: New regression tests and the full existing URIBus suite pass; evidence records commands, results and base SHA.

## Session authorization

The user continuation request of 2026-12-19 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
