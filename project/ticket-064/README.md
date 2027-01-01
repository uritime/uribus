# Ticket 064: Preserve exact UTC microseconds across uribus artifact replay (PLF-44570)

- **ID**: ticket-064
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2027-01-01

## Goal and scope

Preserve the exact epoch microsecond when URI records move between UTC text, temporal paths and integer values. The ServiceRadar catalog checks exposed an error at 249 microseconds and at the edge of the portable integer range.

SESSION_EXECUTION_AUTHORIZATION under the owner request to correct defects in the ServiceRadar URI dependencies. PLF-44570 covers the UTC precision fix, local packaging, tests and independent review for publication to main. No upload to a package index, service change or migration.

## Acceptance criteria

- [x] AC-01: Convert integral epoch microseconds without floating point loss in datetime and ISO inputs, time_path and the record reader. Preserve UTC offset semantics and existing input syntax and failure behavior.
- [x] AC-02: Cover positive, negative, early epoch and 2**53-1 microseconds, adjacent seconds, sub-second boundaries and one offset timestamp. Test an actual record round trip and the linked time path.
- [x] AC-03: Run targeted and relevant regression checks. Verify distribution source parity in a locally built wheel and cross-check against the two ServiceRadar probes. No package publication or changes to running services.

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

## Verification

The previous converter parsed the ISO representation of 249 microseconds
as 248. Eight of the eleven new cases failed before the patch. All eleven
now pass. With APIFit 0.4.2 installed, the suite passed 289 tests and 39
subtests without skips. The isolated wheel contains all 31 source files.
The candidate wheel pair with URTLog PLF-44571 agreed on 100,000 distinct
integral timestamps in the local ServiceRadar replay check. Current logs
and existing packages remain unchanged. No distribution was published.
