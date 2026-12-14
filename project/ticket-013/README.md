# Ticket 013: Add cluster/concentration anomaly parity and live loopback CLI to uribus

- **ID**: ticket-013
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-14

## Goal and scope

Add per-URI failure cluster / concentration anomaly parity and a strict loopback CLI/client to `uritime/uribus`:
- `src/uribus/fluctuations.py`: add `PERSISTENT_URI_FAILURE_CLUSTER` and `ELEVATED_URI_CONCENTRATION` detection matching `uritime/urtlog` continuous audit.
- `src/uribus/live_client.py`, `src/uribus/cli.py`, `src/uribus/__init__.py`: add loopback-only HTTP client (`validate_loopback_api_url`, `call_uribus_procedure`) and `uribus call` / `uribus scope <get|set>` CLI subcommands.
- `tests/test_scope_and_fluctuations.py`: cover cluster/concentration detection, loopback URL validation, and `uribus call` / `uribus scope get` CLI over live local HTTP server.

## Acceptance criteria

- [x] AC-01: `analyze_stream_fluctuations` emits `PERSISTENT_URI_FAILURE_CLUSTER` and `ELEVATED_URI_CONCENTRATION` on qualifying streams without false storm alerts.
- [x] AC-02: `validate_loopback_api_url` enforces loopback-only plain HTTP and `uribus call` / `uribus scope` work end-to-end against loopback HTTP.
- [x] AC-03: Full pytest suite, `./project/governance-check.sh`, and `wellman check` pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 56/100 |
| Complexity | M |
| Estimated effort | 60 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
