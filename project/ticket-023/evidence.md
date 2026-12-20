# Ticket 023 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-023--uribus-query-interface-parity-checker`
- Changed implementation files:
  - `src/uribus/interface_parity.py`
  - `tests/test_interface_parity.py`
- Regression target: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_interface_parity.py` -> 2 passed.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 67 passed, 8 skipped, 23 subtests passed (base suite 65 passed, 8 skipped, +2 new tests).
- Governance: `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- `wellman check --json`: valid true, 0 errors, 1 pre-existing warning.
- Coverage: Python/CLI parity, optional ApiFit unavailable fail-open reporting, shared rows/options and invalid query error parity.
