# Ticket 014: Stream CoTutorial UriBus queries and adapt read-only query requests through ApiFit

- **ID**: ticket-014
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-16

## Goal and scope

Stream JSONL and build query rows once. Adapt CoTutorial filter requests through an optional read-only ApiFit interface with caller-owned paths.

SESSION_EXECUTION_AUTHORIZATION: user requested optimizing CoTutorial dependencies with Bottlenecks and refactoring their APIs with ApiFit.

## Acceptance criteria

- [x] AC-01: Preserve query result shape, filtering, strict errors and order across many files while limiting Python memory.
- [x] AC-02: Validate query argument mapping, refuse unknown options and keep file selection outside transported payloads.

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
