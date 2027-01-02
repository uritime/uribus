# Ticket 066: Check the recipient of each pilot delivery acknowledgment (PLF-44731)

- **ID**: ticket-066
- **Owner**: agent:codex
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2027-01-02

## Goal and scope

PLF-44731 and issue #81 require a matching recipient before a pilot
delivery can record success. Keep the existing request, correlation
and idempotency checks. The reply grants no execution authority.

## Acceptance criteria

- [x] AC-01: Fail closed for a mismatched, missing or non-string node in
  initial and duplicate replies. Keep HOLD and use the normal failure path.
- [x] AC-02: Verify sender records and dead letters, retained receipt identity,
  restart recovery, transport errors, conflicts and one handler invocation.
- [ ] AC-03: Verify this head with the current main on OneDev and request
  independent validation. No deployment or production activation.

## Local verification

Nine regressions failed on the parent. All 15 pilot cases now pass.
The ordinary suite passed 296 tests with eight optional skips. With
the pinned ApiFit profile it passed 304 tests and 40 subtests with
no skips. Testless reported no missing changed statements. Ruff
reported the same 17 findings before and after the patch.

Two loopback runs using URTLog at dc2c735d1fd64f42905d91f9770434b93fe67722
restarted both processes on each of seven attempts. After a reply for
another node the sender recorded unacknowledged. Rebuilding the two
journals still yielded unknown. A matching retry reused the original
receipt with one handler invocation overall. This isolated fixture
executed no external action.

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
