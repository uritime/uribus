# Ticket 031: Record BUS-016 multi-scale slow-consumer RSS and restart benchmark evidence

- **ID**: ticket-031
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-20

## Goal and scope

Record multi-scale BUS-016 slow-consumer, peak RSS (`maxrss_kb`), disk usage, and restart-replay benchmark evidence for `uritime/uribus` in `docs/VERIFICATION.md`, and strengthen `tests/test_bus_benchmark.py` with slow-consumer delay, restart replay, and identity comparison invariant checks.

## Acceptance criteria

- [x] AC-01: Run isolated multi-scale `run_bus_benchmark` measurements (100, 500, and 1000 calls with slow consumer active) and record results plus `compare_bus_benchmarks` ratios in `docs/VERIFICATION.md`.
- [x] AC-02: Add slow-consumer delay, restart replay, disk usage, and self-comparison invariant assertions to `tests/test_bus_benchmark.py`.
- [x] AC-03: Pass `pytest`, `./project/governance-check.sh` (local and `--actor ci`), and `wellman check`.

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
