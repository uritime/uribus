# Ticket 029 evidence

- Base SHA: `1594e8c6e5c354528d8e6f09acfc3a7f839dd28e`
- Worktree: `.worktrees/ticket-029--uribus-compatibility-ci-exact-head-and-base-fix`
- Changed implementation files:
  - `.github/workflows/uribus-compatibility.yml`
- Full suite: `PYTHONPATH=src .venv/bin/python -m pytest -q` -> 90 passed, 8 skipped, 23 subtests passed.
- Governance: `./project/governance-check.sh --base origin/main` -> `GOV-PASS: passed (0 errors, 0 warnings)`.
- CI fix: exact PR head checkout (`github.event.pull_request.head.sha || github.sha`), `fetch-depth: 0`, `WELLMANIFEST_BASE_SHA` for PR base/push before-SHA, and `PYTHONPATH=src` so repo-root artifacts resolve in pytest.
- Branch intentionally does not modify `project/TICKETS.md`.
