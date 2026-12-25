# Context for a URT window

`uribus.urt_window_fetch.fetch_urt_window_context` fetches context for one tenant, one session and one
time window. It fetches in parallel, up to `max_concurrency` at a time.

- A request of another tenant, scope or session, or outside the window and `as_of_us`, is never sent.
  The report lists it as a gap.
- The function returns at `deadline_s` with the results it has. Unfinished requests are gaps, and requests
  that wait in the queue never start.
- Python cannot stop a running thread. Give `fetcher` its own timeout, not much longer than the deadline,
  because a program ends only after its last running fetch.
- `fetcher` reports `bytes` and `cost_usd` itself. `network_mode` is a statement of the caller, so
  `real_network_verified` stays `false`.

## Measurement on 2026-12-25

Public JSON schemas of `wellmanifest.com` over HTTPS, a new connection for each request, one computer,
concurrency 4. The reads are free, so no cost was measured.

| Requests | Deadline | Returned after | Results | Gaps | p95 of one request | Bytes |
| --- | --- | --- | --- | --- | --- | --- |
| 40 | 20 s | 3.92 s | 40 | 0 | 418 ms | 214126 |
| 40 | 20 s | 4.07 s | 40 | 0 | 446 ms | 214126 |
| 40 | 1 s | 1.01 s | 8 | 32 | 425 ms | 69808 |

These numbers describe one site and one connection. They are not a target.
