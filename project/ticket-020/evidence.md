# Ticket 020 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-020--uribus-async-bridge-over-the-shared-semantic-core`
- Changed implementation files:
  - `src/uribus/async_bridge.py`
  - `tests/test_async_bridge.py`
- Regression target: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_async_bridge.py` -> 4 passed.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 69 passed, 8 skipped, 23 subtests passed (base suite 65 passed, 8 skipped, +4 new tests).
- Governance: `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- `wellman check --json`: valid true, 0 errors, 1 pre-existing warning.
- Microbenchmark: 200 sequential async bridged calls 24.439 ms.
- Semantics: every async call delegates to `bus.call`; bounded concurrency, event loop ticker test, cancellation propagation and shutdown drain tested.
