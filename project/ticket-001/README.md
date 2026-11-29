# Ticket 001: Package URI Bus for reuse

- **ID**: ticket-001
- **Owner**: agent:codex
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-11-29

## Goal and scope

Create an installable Python package for new consumers of the existing URTLog URI Bus.

SESSION_EXECUTION_AUTHORIZATION: The user requested creation of the local uritime/uribus project and its reusable Python dependency.

## Acceptance criteria

- [x] AC-01: Install the package with its pinned runtime in a fresh environment and verify that its exports are identical to URTLog's exports.
- [x] AC-02: Execute a local read operation, verify durable PLAN and LOG correlation, then reopen the store and verify the replay returns the same receipt.
