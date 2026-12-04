# Measured performance

**VERIFIED on the local Windows machine with Python 3.13.14 and SQLite 3.50.4.** The scheduler fixture contains 128 tasks in eight parallel chains, limited to four simultaneous tasks. Timings use the monotonic performance counter. Each row summarizes 30 invocations in one process. The SQLite read uses a separate six-task project. [Raw measurements](../evaluations/performance.json)

| Operation | Median | 95th percentile |
|---|---:|---:|
| Parse and validate 128 tasks | 2.3048 ms | 3.2282 ms |
| Allocate the resource-aware schedule | 5.5479 ms | 8.0075 ms |
| Compute precedence-only critical path | 0.5235 ms | 0.6673 ms |
| Read a six-task project snapshot | 0.6055 ms | 0.8032 ms |

The scheduler’s peak traced Python allocation was 220,548 bytes in a separate invocation. This measurement excludes interpreter memory and native allocations. An empty version 3 database occupied 122,880 logical bytes. After six verified fixture tasks and their checkpoints, the database occupied 147,456 bytes.

Reproduce with `python -B -m evaluations.benchmark`. Host load, filesystem behavior, graph shape and the number of availability windows affect these results. The test measures local planning and state operations. Live model latency and specialist execution time are unmeasured.

