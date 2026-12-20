# Ticket 027 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-027--uribus-readme-documentation-navigation`
- Changed implementation files:
  - `README.md`
- Regression/verification: `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 65 passed, 8 skipped, 23 subtests passed (README-only change).
- Coverage: README links docs/usage.md and docs/information/uribus.md, adds quick-start install and UriBus call example.
