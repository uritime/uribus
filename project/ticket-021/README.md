# Ticket 021: URIBus call benchmark and baseline comparison

- **ID**: ticket-021
- **Owner**: opencode (session uritime-audit-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-19

## Goal and scope

Implement BUS-016 deterministic bus benchmark harness measuring call latency
percentiles, throughput, RSS, disk, restart/replay latency and baseline/candidate
comparison ratios.

## Acceptance criteria

- [ ] AC-01: Harness reports p50/p95/p99 call latency, throughput, maxrss KiB, disk bytes and restart replay latency.
- [ ] AC-02: Baseline comparison computes deterministic delta ratios for key metrics.
- [ ] AC-03: New regression tests and the full existing URIBus suite pass; evidence records commands, results and base SHA.

## Session authorization

The user continuation request of 2026-12-19 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
