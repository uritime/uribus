# Ticket 007: feat(uribus): add HiL deployed status and actor timeline projection

- **ID**: ticket-007
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-13

## Goal and scope

Add HiL actor attribution helpers, `deployed` / `awaiting_human` / `approved` / `rejected` status-to-stage mapping, normalized `custody` preservation, and chronological `hil_actor_timeline` projection in `src/uribus/hil.py` and `src/uribus/records.py` with tests in `tests/test_hil_timeline.py`.

## Acceptance criteria

- [x] AC-01: `build_hil_record` validates canonical `<kind>:<name>` actors, sets default HiL lifecycle stages (`deployed`, `human_decided`, `dispatched`, `awaiting_human`, `verified`), and preserves normalized `custody`.
- [x] AC-02: `hil_actor_timeline` orders records chronologically per `run_id` and accurately computes `deployed`, `verified`, `awaiting_human`, and `actors_observed`.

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
| Estimated effort | 54 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
