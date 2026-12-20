# Ticket 018 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-018--uribus-hardening-runtime-protocols-and-durable-retry-dlq`
- Changed implementation files:
  - `src/uribus/__init__.py`
  - `src/uribus/protocols.py`
  - `src/uribus/delivery.py`
  - `tests/test_protocols.py`
  - `tests/test_delivery.py`
- Regression target: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_protocols.py tests/test_delivery.py` -> 5 passed.
- Full suite (with URTLog ticket-269 sources on PYTHONPATH): 70 passed, 8 skipped, 23 subtests passed (baseline: 65 passed, 8 skipped, 23 subtests passed).
- Governance: `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- `wellman check --json`: valid true, 0 errors, warning only (validator scanner not installed).
- Benchmark (median of 3 runs): call p50 3.0688 ms -> 2.8889 ms; p95 3.7692 ms -> 3.4868 ms; maxrss 31984 KiB -> 32176 KiB.
- Public API: `uribus.__all__` remains URTLog-identical; new names are additive module attributes and modules (`uribus.protocols`, `uribus.delivery`).
