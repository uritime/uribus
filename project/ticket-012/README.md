# Ticket 012: Add scope_uri/event_type tolerant upcasting and continuous fluctuation audit CLI to uribus

- **ID**: ticket-012
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-14

## Goal and scope

Add tolerant `upcast_record()` support (`scope_uri`, `event_type`, `anomaly_class`, `preserved_extensions`) and `uribus audit` short- vs long-term traffic fluctuation & schema-drift detection CLI.

## Acceptance criteria

- [x] AC-01: `upcast_record()` and `analyze_stream_fluctuations()` handle heterogeneous schemas losslessly without breaking strict `normalize_record()`.
- [x] AC-02: `uribus audit` CLI and unit tests pass (`pytest tests -q` + `./project/governance-check.sh`).

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
