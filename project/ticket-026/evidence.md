# Ticket 026 evidence

- Base SHA: `7bec8f9c6c22ad8ca1677dd9b23aa7d4943b451b`
- Worktree: `.worktrees/ticket-026--uribus-python-compatibility-ci-matrix`
- Changed implementation files:
  - `.github/workflows/uribus-compatibility.yml`
- Verification: YAML parses via PyYAML; `./project/governance-check.sh --base main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 65 passed, 8 skipped, 23 subtests passed (workflow-only change).
- Coverage: Python 3.11/3.12/3.13 matrix, pinned checkout/setup-python SHAs, read-only permissions, push/PR to main, no publish or secret usage, declared uritime-urtlog dependency installed via package metadata.
