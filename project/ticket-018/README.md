# Ticket 018: URIBus hardening: runtime protocols and durable retry DLQ

- **ID**: ticket-018
- **Owner**: opencode (session uritime-audit-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-19

## Goal and scope

Implement BUS-002 explicit runtime store/transport/router protocols and BUS-008
deterministic retry and durable dead-letter queue helpers in the uribus SDK,
keeping all existing imports and runtime re-exports compatible.

## Acceptance criteria

- [ ] AC-01: `uribus.protocols` defines structural `StoreProtocol`, `TransportProtocol` and `RouterProtocol` compatible with the URTLog runtime.
- [ ] AC-02: `uribus.delivery` provides deterministic jittered backoff, timeout/retry budget, durable DLQ persistence and controlled redrive.
- [ ] AC-03: New regression tests and the full existing URIBus suite pass.
- [ ] AC-04: Evidence records changed files, commands, results and base SHA.

## Session authorization

The user request of 2026-12-19 explicitly directs executing this audit and
refactoring autonomously as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
