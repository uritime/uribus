# Ticket 060: Bump uribus version to 0.3.1 for wheel parity

- **ID**: ticket-060
- **Owner**: agent:antigravity
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Bump `uribus` from `0.3.0` to `0.3.1` in `VERSION` and `pyproject.toml`, and update `tests/test_apifit_shared_profile.py` to read `VERSION` dynamically (asserting `0.3.1`) so a fresh local `dist/uribus-0.3.1-py3-none-any.whl` can be built alongside the preserved `0.3.0` artifact, restoring `wellmanifest/python` (`PYTHON-DIST-001` / `PYTHON-DIST-003`) parity after `evidence_view.py` and `task_attribution.py` merged.

- No runtime code or dependency changes.
- No PyPI upload and no overwrite of `dist/uribus-0.3.0-*`.

## Acceptance criteria

- [ ] AC-01: `pytest -q`, `ruff check tests/test_apifit_shared_profile.py`, `./project/governance-check.sh`, and `wellman check` pass with 0 errors.
- [ ] AC-02: After merge, building `dist/uribus-0.3.1-py3-none-any.whl` and running `twine check --strict` makes `wellman fleet check` and `wellman cotutorial run fleet-check` pass (`valid: true, errors: 0`).

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.
