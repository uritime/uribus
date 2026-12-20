# Ticket 022: URIBus reusable transport contract checker

- **ID**: ticket-022
- **Owner**: opencode (session uritime-audit-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-19

## Goal and scope

Implement BUS-012 reusable transport contract checks over the public
subscribe/publish/request/reply surface so in-process and future optional
transports share one deterministic conformance contract.

## Acceptance criteria

- [ ] AC-01: Checker validates exact/wildcard subscribe, publish delivery count, queue-group distribution, request/reply, unsubscribe, cloud-export denial and reconnect callback.
- [ ] AC-02: InMemoryUriTransport passes all checks and a broken transport fails deterministically.
- [ ] AC-03: New regression tests and the full existing URIBus suite pass; evidence records commands, results and base SHA.

## Session authorization

The user continuation request of 2026-12-19 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
