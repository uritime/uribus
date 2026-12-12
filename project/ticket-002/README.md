# Ticket 002: Extract shared time, URI, record-builder and CLI components

- **ID**: ticket-002
- **Owner**: agent:opencode
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-12

## Goal and scope

Use the reDUP findings to extract the next reusable components from the
UriBus package: UTC time helpers, URI decomposition, the canonical 5-mode
record builder, and the shared query CLI option surface. Refactor the existing
`records`, `query`, `tui` and `cli` modules to consume them, and remove the
`record_ticket`/`record_repo` duplicate.

## reDUP evidence

- `uribus` scan: `record_ticket` and `record_repo` are a 100% structural
  6-line duplicate in `src/uribus/records.py` (`d27a98aee7e57e80`).
- `uribus` vs `urtlog`: `now_us` is the repeated 100% structural time helper.
- `cotutorial` scan: `_ws_send_masked` / `_ws_send_masked_text` duplicate
 16 lines; the cotutorial ticket-099 extraction follows the same evidence.

SESSION_EXECUTION_AUTHORIZATION: The user asked on 2026-12-12 to continue,
investigate duplicates through reDUP, and extract further components.

## Acceptance criteria

- [x] AC-01: `uribus.time` owns `now_us`, `format_us`, `time_path` and `parse_time_us`; `records` and `query` import them without behavior change.
- [x] AC-02: `uribus.uri` owns `parse_uri_parts` and `clean_segment`; the builder and any producer can reuse them.
- [x] AC-03: `uribus.record_builder.build_record` emits deterministic v1 records, supports the legacy v2 schema, and accepts an application redaction hook.
- [x] AC-04: `uribus.cli_common` owns the shared query/TUI argparse options and stdin/path input; `uribus.cli` uses it.
- [x] AC-05: `record_ticket`/`record_repo` share one alias helper; the full suite passes and governance is green.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
