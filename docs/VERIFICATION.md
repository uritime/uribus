# Verification and Benchmark Evidence

Baseline test suite verification on `uritime/uribus` (`ticket-031` atop `bc76d40f6d973cf5638c93b3f2e22320858f77e6`, Python 3.12):

- Without `apifit` on `PYTHONPATH`: `95 passed, 8 skipped, 38 subtests passed` (`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider -p no:wellmanifest_governance`, skipping optional `apifit` integration cases when `apifit` is not installed in the default environment).
- With `apifit` on `PYTHONPATH`: `103 passed, 38 subtests passed` full suite (and `18 passed` across `tests/test_query_api.py` and `tests/test_interface_parity.py`).

## BUS-016 Multi-Scale Slow-Consumer, RSS, and Restart Benchmark

Measured with `uribus.bus_benchmark.run_bus_benchmark` (schema `uritime.uribus.bus-benchmark/v1`) in isolated subprocesses using fresh temporary state directories (`handler_delay_s=0.0`, `slow_consumer_delay_s=0.01`):

| Calls | Slow msgs | p50 (ms) | p95 (ms) | p99 (ms) | Throughput (calls/s) | Restart replay (ms) | Replay verified | Slow consumer (ms) | Max RSS (KB) | Disk (bytes) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | ---: |
| 100 | 10 | 4.79 | 14.66 | 54.44 | 142.05 | 0.98 | `true` | 104.63 | 39,652 | 1,818,774 |
| 500 | 25 | 5.03 | 22.34 | 43.94 | 122.04 | 0.93 | `true` | 258.23 | 38,116 | 7,739,396 |
| 1000 | 50 | 4.84 | 13.61 | 36.26 | 145.11 | 0.96 | `true` | 570.45 | 38,360 | 15,184,192 |

### Baseline Comparison (`calls=100` -> `calls=1000`)

Computed with `uribus.bus_benchmark.compare_bus_benchmarks` (schema `uritime.uribus.bus-benchmark-comparison/v1`):

| Metric | Baseline (`100`) | Candidate (`1000`) | Ratio | `better_or_equal` |
| --- | ---: | ---: | ---: | :---: |
| `call_ms.p50` | 4.785423 | 4.842674 | 1.0120 | `false` |
| `call_ms.p95` | 14.664090 | 13.606865 | 0.9279 | `true` |
| `call_ms.p99` | 54.441035 | 36.257501 | 0.6660 | `true` |
| `throughput_per_s` | 142.049263 | 145.112249 | 1.0216 | `true` |
| `restart_replay_ms` | 0.983389 | 0.959599 | 0.9758 | `true` |
| `maxrss_kb` | 39,652.0 | 38,360.0 | 0.9674 | `true` |
| `disk_bytes` | 1,818,774.0 | 15,184,192.0 | 8.3486 | `false` |

Observations:
- Peak resident memory (`maxrss_kb`) remained nearly constant (~38–40 MB) between 100 and 1000 calls, while persistent journal/bus storage (`disk_bytes`) scaled approximately linearly (~8.35x for 10x calls).
- Restart replay (`restart_replay_ms`) stayed sub-millisecond (0.93–0.98 ms) with `replay_verified: true` across all three scales.
- Slow-consumer drain latency scaled cleanly with message count and per-message handler delay (`10 * 0.01s -> 104.63 ms`, `25 * 0.01s -> 258.23 ms`, `50 * 0.01s -> 570.45 ms`).

### Reproduction

```bash
PYTHONPATH=src python3 - <<'PY'
import json
import tempfile
from pathlib import Path
from uribus.bus_benchmark import run_bus_benchmark

for calls, slow in ((100, 10), (500, 25), (1000, 50)):
    with tempfile.TemporaryDirectory() as tmp:
        report = run_bus_benchmark(
            calls=calls,
            state_dir=Path(tmp) / f"bench-{calls}",
            handler_delay_s=0.0,
            slow_consumer_messages=slow,
            slow_consumer_delay_s=0.01,
        )
        print(json.dumps(report))
PY
```
