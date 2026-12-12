# Ticket 001: Package URI Bus for reuse

- **ID**: ticket-001
- **Owner**: agent:opencode
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-11-29

## Goal and scope

Create an installable Python package for new consumers of the existing URTLog URI Bus, and expose the read-only record stream as a first-class API: JSONL reader/writer, run and causation indexes, filters, one shared SQL-subset query parser, and a TUI.

The 2026-12-12 handoff `cotutorial/docs/analysis/uribus-and-cotutorial-query-handoff.md` requested this extraction. This ticket continues the idle-eligible `agent:codex` work after takeover by `agent:opencode`.

SESSION_EXECUTION_AUTHORIZATION: The user requested creation of the local uritime/uribus project and its reusable Python dependency, and then explicitly asked to execute the URibus/query handoff.

## Acceptance criteria

- [x] AC-01: Install the package with its pinned runtime in a fresh environment and verify that its exports are identical to URTLog's exports.
- [x] AC-02: Execute a local read operation, verify durable PLAN and LOG correlation, then reopen the store and verify the replay returns the same receipt.
- [x] AC-03: Read both `uritime.urtlog.record/v2` and `uritime.uribus.record/v1` JSONL without changing the producer, with run/causation indexes and the documented filters.
- [x] AC-04: Run the SQL subset (`select/from/where/group by/order by/limit`, comparisons, in/like, and/or/not, time sugar) through the shared `uribus.query` parser with a stdlib sqlite3 backend.
- [x] AC-05: Exercise the headless TUI model (live-tail reload, filters, sort, group by run, plan view, detail, export) while the curses loop remains a thin adapter.

## Delivered surface

- `uribus.records`: JSONL read/write, v1/v2 normalization, run and causation indexes.
- `uribus.query`: shared SQL-subset parser and sqlite3-backed executor.
- `uribus.tui`: headless state/render/export plus the curses live-tail loop.
- `uribus` CLI: `query` and `tui` subcommands with stable `--json/--jsonl`.

The runtime stays in URTLog; the compatibility shim keeps `uritime.urtlog.record/v2` producers working.
