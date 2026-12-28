# Ticket 047: Add docs README index for wellmanifest/docs adoption

- **ID**: ticket-047
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-28

## Goal and scope

Add the tracked documentation index `docs/README.md` linking all existing
documents under `docs/` as the prerequisite for adopting the `wellmanifest/docs`
standard (`3c44d73f5c8c80d4db7c46777b9fc82439343d3f`).

No runtime code, tests, or `.governance/` files are modified in this ticket.
`.governance/docs.json` will be added separately under the `governance`
workstream once `docs/README.md` is merged.

## Deliverables

- `docs/README.md`

## Acceptance criteria

- [x] AC-01: `docs/README.md` links every existing Markdown document in `docs/`.
- [x] AC-02: `pytest`, `./project/governance-check.sh`, and `wellman check` pass with 0 errors.

## Verification

- `PYTHONPATH=src python3 -m pytest -q`
- `./project/governance-check.sh`
- `wellman check`

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 32/100 |
| Complexity | S |
| Estimated effort | 27 min |
| Planning budget | 30 min |
| Split recommended | no |

Diagnostics: RADAR-ACCEPTANCE-MISSING.
<!-- ticket-radar:end -->
