# Ticket 044: Bump uribus to 0.3.0 for PyPI release

- **ID**: ticket-044
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-26

## Goal and scope

Bump `uribus` package version from `0.2.0` to `0.3.0` (`VERSION`, `pyproject.toml`) for PyPI release, with zero runtime behavior or dependency changes (`CHANGELOG.md` is owned by `governance` and left untouched).

## Acceptance criteria

- [x] AC-01: `VERSION` and `pyproject.toml` declare `0.3.0`.
- [x] AC-02: `uribus-0.3.0-py3-none-any.whl` and `uribus-0.3.0.tar.gz` pass `twine check`, install cleanly in isolated CPython 3.13.12 venv (`uritime-urtlog==0.4.3`), and pass `pytest -q` (`189 passed, 8 skipped, 39 subtests passed in 10.96s`).
- [x] AC-03: `./project/governance-check.sh` reports `GOV-PASS: passed (0 errors, 0 warnings)`.

## Verification evidence

- Published URL: `https://pypi.org/project/uribus/0.3.0/`
- `uribus-0.3.0-py3-none-any.whl` SHA-256: `20c7943a8e351bbf0cf5e10a49ca51420cfb068843ad23acf1c390aa8120c548`
- `uribus-0.3.0.tar.gz` SHA-256: `2013552cb5477d5107c45977d1c8e0fc1e364ae8ad1e822b0e9e7350dbaf5afa`
- Clean CPython 3.13.12 venv (`uritime-urtlog==0.4.3`): `189 passed, 8 skipped, 39 subtests passed in 10.96s`.
- CoTutorial receipt: `.subactor/recovery/pypi-0-3-0/receipt.json` (`digestMatches=True`, `schemaMatches=True`).
