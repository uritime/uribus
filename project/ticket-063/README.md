# Ticket 063: FBB-12 Correlate and replay synthetic Booking Bridge events

- **ID**: ticket-063
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-31

## Goal and scope

Turn synthetic FBB-09 pending rows into URI Bus log records and replay a
complete outbox in order. Recover by reading the same JSONL stream again.
PLF-44425, issue #75. No live writes, source acknowledgements, personal data,
ticket inference, deployment or new dependencies.

## Acceptance criteria

- [x] AC-01: Bind request, offer and booking on every event without exposing free text or provider data.
- [x] AC-02: Replay native and legacy JSONL after restart, ignore exact retries, reject gaps and collisions.
- [x] AC-03: Reject mismatched identity and impossible booking or payment transitions without advancing the cursor.
- [x] AC-04: Verify the synthetic Fabless offer ledger handoff and preserve the production hold.

## Local verification

The focused tests passed 41 cases. The full shared ApiFit profile passed
278 tests and 39 subtests with zero skips. The primary Python environment
had older URI Bus distribution metadata. We checked the source import path,
then built the 0.3.1 candidate offline and verified 31 Python modules against
the source archive, wheel and isolated installation.

A synthetic run of Fabless FBB-09 at a8afd1ef20004402b54329f9865e6a3fe6a9ebda
produced SLOT_HELD, PROVIDER_CONFIRMED, BOOKED and CANCEL_PENDING.
The native and legacy readers both ignored a late repeat of the third row,
including after restart. The terminal observation remained CANCEL_PENDING.

Use a separate stable 32-character lowercase hexadecimal stream identifier
per synthetic ledger. Supply observation time in microseconds. The reader
needs the full sequence from 1, including records already acknowledged by a
consumer. It does not repair gaps, authenticate a source, grant a booking,
assign a Planfile ticket or perform a payment. No release or live import.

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
