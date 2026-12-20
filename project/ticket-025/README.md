# Ticket 025: URIBus URI registry contract checker

- **ID**: ticket-025
- **Owner**: opencode (session uritime-audit-20261219)
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-20

## Goal and scope

Add a reusable deterministic URI registry contract checker (BUS-004) that
validates entries (URI, runtime, language, effects, permissions, version,
parameters, capabilities/advisory fields) and verifies behavior through the
existing `PolyglotUriCatalog`.

## Acceptance criteria

- [ ] AC-01: Valid entries normalize deterministically and resolve through the existing catalog with preserved version/effects/parameters.
- [ ] AC-02: Advisory/proposal-only entries remain non-resolvable for execution; parameter schema and semver are validated.
- [ ] AC-03: Duplicate/conflicting entries and invalid fields fail closed.
- [ ] AC-04: Tests and full existing URIBus suite pass; evidence records commands, results and base SHA.

## Session authorization

The user continuation request of 2026-12-19 extends the authorized URITime
audit/refactoring session as `SESSION_EXECUTION_AUTHORIZATION`. No push or
package publication is authorized.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
