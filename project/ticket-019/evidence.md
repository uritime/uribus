# Ticket 019 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-019--uribus-durable-subscriptions-and-bounded-backpressure`
- Changed implementation files:
  - `src/uribus/backpressure.py`
  - `src/uribus/subscriptions.py`
  - `tests/test_backpressure.py`
  - `tests/test_subscriptions.py`
- Regression target: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_subscriptions.py tests/test_backpressure.py` -> 6 passed.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 71 passed, 8 skipped, 23 subtests passed (base suite 65 passed, 8 skipped, +6 new tests).
- Governance: `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- `wellman check --json`: valid true, 0 errors, 1 pre-existing warning.
- Microbenchmark: bounded queue 1000 puts 1.561 ms (900 dropped-oldest, 100 drained); durable cursor fetch/ack 1000 records 13.738 ms.
