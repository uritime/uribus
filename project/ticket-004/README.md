# Ticket 004: Prove protected OneDev coverage with a no-op canary

- **ID**: ticket-004
- **Owner**: agent:opencode
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-12

## Goal and scope

Keep a documentation-only pull request open so the deployed OneDev coordinator
can emit `onedev/local-verify` for `uritime/uribus`. This is the canary for the
publication gap in planfile PLF-003 / GitHub issue #5.

## Acceptance criteria

- [x] AC-01: A docs-only PR is opened and left open for observation.
- [ ] AC-02: The exact head receives `onedev/local-verify=success`.
- [ ] AC-03: If the check does not appear, record the explicit-profile and deploy requirement in the issue.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
