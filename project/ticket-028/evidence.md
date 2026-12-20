# Ticket 028 evidence

- Base SHA: `5479ba20fcbc5a259ccd7aa9dfd1de565e8d584e`
- Worktree: `.worktrees/ticket-028--uribus-shared-golden-contract-validation`
- Changed implementation files:
  - `models/golden-contract-v1.json` (byte-identical to URT shared fixture, SHA-256 `3b6ae8bb8aa371eb13f9585c43ea53f0dbdf1bdfe5c40917cb71243155b588bd`)
  - `models/test_shared_golden_contract.py`
- Targeted regression: `PYTHONPATH=src .venv/bin/python -m pytest -q models/test_shared_golden_contract.py` -> 2 passed.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 90 passed, 8 skipped, 23 subtests passed.
- Governance: `./project/governance-check.sh --base origin/main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- Contract check: `build_record(..., schema=LEGACY_RECORD_SCHEMA)` reproduces both golden LOG/PLAN DSL records exactly; fixture schema/version, prefixes, status defaults, URL/URI/URN/URT identifiers and error codes validated without skip paths.
- Shared index note: branch does not modify `project/TICKETS.md`; ticket directory and evidence are the delivery evidence.
