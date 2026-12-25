# Ticket 042: Fix r0/r1/r2 thread-order flake in test_urt_window_fetch

- **ID**: ticket-042
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION

## Goal and scope

Fix the non-deterministic thread-order assertion (`started == ["r0", "r1", "r2"]`) and unguarded `started.append` in `tests/test_urt_window_fetch.py::test_returns_at_the_deadline_while_a_fetch_still_runs` reported in `Scope-Ecosystem-Atlas-r6.2` for PR `#51` (`Python 3.13` observing `["r0", "r2", "r1"]`).

`SESSION_EXECUTION_AUTHORIZATION`: Authorized continuation (`"kontynuuuj"`) executing unblocked `Scope-Ecosystem-Atlas-r6.2` defect work while `digitaltwin-run/twin` awaits owner promotion of `subactor/validator-agent@46150d2f`. Protected publication only.

## Acceptance criteria

- [x] AC-01: `started.append` is guarded by a `threading.Lock` and the assertion checks `sorted(started) == ["r0", "r1", "r2"]` (exact multiset, no duplicates, waiting `r3`/`r4`/`r5` never start after deadline).
- [x] AC-02: `tests/test_urt_window_fetch.py` passes reliably across repeated runs and `./project/governance-check.sh` exits 0.

## Evidence

- Base SHA: `1565805306674ad2c38331b65d8778e0a7fe8b22`.
- Production code `src/uribus/urt_window_fetch.py` submits `r0..r5` to `ThreadPoolExecutor(max_workers=2)` and calls `shutdown(wait=False, cancel_futures=True)` at the deadline; worker thread scheduling between `r1` and `r2` is legitimately non-deterministic.
