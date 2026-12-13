# Ticket 006: Add CONTRACT records to the URI Bus builder

- **ID**: ticket-006
- **Owner**: agent:opencode
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-13
- **Depends on**: uritime/urtlog ticket-221

## Goal and scope

The canonical URTLog DSL now defines `CONTRACT` as a transparent, inert record
kind. Add the same mode to the URI Bus `build_record` projection so producers can
emit a contract record with a closed `CONTRACT(...)` clause and a stable
`CONTRACT <id>` summary.

A contract carries its id, digest, parties, term references and optional
effective/expiry/predecessor fields. It does not grant execution, sync, review,
merge or configuration authority; `CONFIG` remains a separate concern.

## Acceptance criteria

- [x] AC-01: `build_record(kind="contract")` emits kind `contract`, status
      `proposed` by default, stage `defined`/`ratified`/`completed`, log type
      `contract`, and a `CONTRACT(...)` DSL clause.
- [x] AC-02: Missing contract metadata, a non-sha256 digest, or no parties fail
      closed before a record is emitted.
- [x] AC-03: Explicit `active` status selects the `ratified` stage; terminal
      contract statuses select `completed`.
- [x] AC-04: Targeted regression tests pass under the canonical UrtLog source.

## Validation

```bash
PYTHONPATH=... python3 -m pytest -q tests/test_components.py tests/test_records_query.py
```

The full suite requires the exact pinned `uritime-urtlog` dependency; a newer
UrtLog source changes replay authorization semantics and is not a valid test
substitute for this consumer change.

## Authority boundary

No protected registry, deployment, configuration or merge effect is included.
