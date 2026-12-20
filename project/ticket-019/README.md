# Ticket 019: URIBus durable subscriptions and bounded backpressure

- **ID**: ticket-019
- **Owner**: opencode (session uritime-audit-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-19

## Goal and scope

Implement BUS-010 durable per-consumer subscription cursors with ack, resume,
replay and isolation, plus BUS-009 bounded queue backpressure with deterministic
overflow accounting and metrics.

## Acceptance criteria

- [ ] AC-01: DurableSubscriptionStore persists per-consumer cursor positions in SQLite, supports ack/resume/replay and isolates consumers.
- [ ] AC-02: BoundedQueue enforces capacity with explicit block/drop-oldest/drop-newest policies and deterministic counters.
- [ ] AC-03: New regression tests and the full existing URIBus suite pass; evidence records commands, results and base SHA.

## Session authorization

The user continuation request of 2026-12-19 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
