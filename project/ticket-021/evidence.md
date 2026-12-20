# Ticket 021 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-021--uribus-call-benchmark-and-baseline-comparison`
- Changed implementation files:
  - `src/uribus/bus_benchmark.py`
  - `tests/test_bus_benchmark.py`
- Regression target: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_bus_benchmark.py` -> 2 passed.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 67 passed, 8 skipped, 23 subtests passed (base suite 65 passed, 8 skipped, +2 new tests).
- Governance: `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- `wellman check --json`: valid true, 0 errors, 1 pre-existing warning.
- 100-call recording run: call p50/p95/p99 3.489/4.699/6.161 ms; throughput 281.43 calls/s; restart replay 0.762 ms and verified; maxrss 32136 KiB; disk 1822846 bytes.
