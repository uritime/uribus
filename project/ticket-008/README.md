# Ticket 008: sync urtlog pin and bus-02 reopen replay test

- **ID**: ticket-008
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-13

## Goal and scope

Align `uritime-urtlog` dependency pin in `pyproject.toml` with `uritime/urtlog` `origin/main` (`f3a52c8ae4f9eb1b1cdd72522b949f010f4fb181`, containing BUS-02 re-authorized replay) and update `tests/test_public_api.py` so `test_plan_log_and_replay_after_reopening_the_store` re-registers the handler per BUS-02 while `test_replay_after_reopening_without_handler_fails_closed` proves reopening without a handler fails closed with `UriBusNotFoundError`.

## Acceptance criteria

- [ ] AC-01: Scope is approved by a human owner.
- [x] AC-02: `pyproject.toml` pins `uritime-urtlog @ git+https://github.com/uritime/urtlog.git@f3a52c8ae4f9eb1b1cdd72522b949f010f4fb181`.
- [x] AC-03: `pytest -q` passes 100% (`23 passed`) with `uritime/urtlog` `f3a52c8ae4f9eb1b1cdd72522b949f010f4fb181`.
- [x] AC-04: Reopening without registering the handler raises `urtlog.UriBusNotFoundError`.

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
| Estimated effort | 47 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
