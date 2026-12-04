# Performance

Measured on 2026-11-30 with `python -m evaluations.measure` (raw: `evaluations/performance.json`). Machine: Windows 11 (10.0.26200), Intel64 Family 6 Model 197, Python 3.13.14. Single process, no model calls.

## Footprint

| Item | Value |
|---|---|
| Runtime dependencies | `jsonschema` 4.26 (pulls `attrs`, `referencing`, `rpds-py`, `jsonschema-specifications`) — the same dependency ATLAS and TITAN already use |
| Package source | 39 files, 381 KiB (`nexus/`, including the knowledge base and manifest) |
| Background processes / servers | none |
| Local models | none |
| `ruff` | development only, not a runtime dependency |

## Startup

| | Median of 7 runs |
|---|---|
| Interpreter start (`python -c pass`) | 172.5 ms |
| Interpreter + `import nexus, nexus.__main__` | 551.1 ms |
| **NEXUS import overhead** | **378.6 ms** |

Most of the overhead is importing `jsonschema` and compiling the regular-expression tables at import time. Knowledge notes, the system prompt, memory stores and model gateways are created lazily (only when used).

## Per-task latency (in-process, deterministic paths)

| Workload | Runs | Median | p95 | Max | Peak Python allocation |
|---|---|---|---|---|---|
| Decision matrix + weight sensitivity (3 options × 3 criteria) | 20 | 4.5 ms | 9.7 ms | 19.6 ms | 48 KiB |
| Scenario comparison (3 × 3) | 20 | 1.9 ms | 2.5 ms | 2.5 ms | 37 KiB |
| Free-text first-principles analysis | 20 | 1.9 ms | 3.5 ms | 3.6 ms | 40 KiB |
| Specialist review, 4 reports | 20 | 13.5 ms | 16.1 ms | 16.6 ms | 116 KiB |
| Specialist review, 12 reports (maximum allowed) | 20 | 60.0 ms | 65.5 ms | 66.3 ms | 385 KiB |
| Tornado, 8 variables, 256 corner combinations (maximum) | 5 | 51.2 ms | 52.5 ms | 52.6 ms | 54 KiB |
| Resource allocation, 16 options, 65,536 subsets (maximum) | 5 | 870 ms | 923 ms | 937 ms | 50 KiB |

Across the 33-case evaluation suite: median 1.59 ms, p95 8.18 ms, max 12.68 ms (excluding the deliberate timeout case).

The exhaustive allocation is the only expensive path; it is bounded by the 16-option schema limit and runs in a worker thread so the deadline and cancellation still apply. Conflict detection in reviews is pairwise over findings (quadratic), bounded by 12 reports × 120 findings each.

## Model cost profile

| Mode | Model calls (max) | Measured with mock |
|---|---|---|
| quick | 0 | 0 |
| standard (free text) | 1 | 1 call, 160 in / 110 out tokens (mock values) |
| deep | 2 (+1 repair each) | 2 calls |
| any structured analysis | 0 | 0 |

Real token counts and latencies depend on the provider and model; none were measured because no provider was available.

## Optimisation notes

- Deterministic tools replace model arithmetic entirely; most tasks need no model call.
- Possible improvements if startup time matters: lazy-import the review and strategy modules; cache compiled JSON-schema validators per tool. Not done because 0.38 s is acceptable for an in-process library and the CLI.
- The allocation search could use dynamic programming for larger inputs; the 16-option cap keeps the exact search under one second.
