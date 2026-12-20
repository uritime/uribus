# Ticket 031 Verification Evidence

- Scope: Record BUS-016 multi-scale (`100`, `500`, `1000` calls) `run_bus_benchmark` measurements and `compare_bus_benchmarks` (`100 -> 1000`) comparison in `docs/VERIFICATION.md`, and add slow-consumer delay and restart replay invariant test coverage in `tests/test_bus_benchmark.py`.
- Touched deliverable paths:
  - `docs/VERIFICATION.md`
  - `tests/test_bus_benchmark.py`
  - `project/ticket-031/README.md`
  - `project/ticket-031/intent.json`
  - `project/ticket-031/evidence.md`
- Verification runs executed inside the ticket worktree after final edits (see command outputs during ticket verification):
  - `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider -p no:wellmanifest_governance tests/test_bus_benchmark.py`
  - `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider -p no:wellmanifest_governance`
  - `./project/governance-check.sh`
  - `./project/governance-check.sh --actor ci`
  - `wellman check`
