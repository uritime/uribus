# Ticket 030 evidence

- Base SHA: `8c89a509f58d5aa5ea9862fd523d736969fc514b`
- Worktree: `.worktrees/ticket-030--expose-uribus-additive-module-surfaces-and-harden-optional-apifit-boundary`
- Changed files:
  - `src/uribus/__init__.py`
  - `src/uribus/query_api.py`
  - `src/uribus/interface_parity.py`
  - `tests/apifit/requirements.txt`
  - `tests/test_public_api.py`
  - `tests/test_query_api.py`
  - `tests/test_interface_parity.py`
- Preserves `uribus.__all__` URTLog-identical while lazily resolving `ADDITIVE_MODULES`.
- Branch intentionally omits `project/TICKETS.md`.
