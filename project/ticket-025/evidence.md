# Ticket 025 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-025--uribus-uri-registry-contract-checker`
- Changed implementation files:
  - `src/uribus/registry_contract.py`
  - `tests/test_registry_contract.py`
- Regression target: `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_registry_contract.py` -> 2 passed.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 67 passed, 8 skipped, 23 subtests passed (base suite 65 passed, 8 skipped; +2 registry contract tests).
- Governance: `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- `wellman check --json`: valid true, 0 errors, 1 pre-existing warning.
- Coverage: deterministic entry normalization, URI/semver/parameter/runtime/language validation, advisory/proposal-only isolation, catalog resolution parity and duplicate/conflict fail-closed behavior.
