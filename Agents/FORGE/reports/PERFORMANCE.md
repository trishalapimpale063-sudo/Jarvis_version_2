# Measured performance

Measurements below cover FORGE's own indexer on Windows-11-10.0.26200-SP0, CPython 3.12.14. Nine paired runs used the same 15 eligible source files and 1,182 source bytes. The fixture has 16 files in total, including a build artifact excluded from the source index.

| Operation | Samples | Median |
| --- | ---: | ---: |
| Index, parsed-summary cache cleared before each pair | 9 | 13.59 ms |
| Index again on identical bytes, parsed-summary cache populated | 9 | 10.46 ms |
| Complete profile request on the evolving evaluation project | 5 | 13.19 ms |

The benchmark uses a monotonic timer, one process and the same interpreter and fixture for both index conditions. It clears FORGE's parsed-summary cache before each pair. Filesystem and OS caches remain uncontrolled. A warm index still reads and hashes fresh bytes. Editing a file invalidates its summary; a regression test checked that changed symbols appear in the next index.

Run `python -B evaluations/benchmark.py` to reproduce the measurements. All per-run values and cache-hit counts are preserved in the machine-readable record. [Raw data](evaluation.json)

## Operating limits

A task scans at most 16,000 directory entries, indexes up to 600 eligible sources, reads up to 256 KiB per source and budgets 12 MiB of ordinary file reads. The repository index avoids virtual environments, build output and other protected content. A storage run inventories sizes first, then streams eligible equal-sized candidates under a separate default 64 MiB hash budget. Lower bounds and omissions appear in the results.

The `profile` tool reports measured indexing time, file count, indexed bytes and cache hits. It also reports hypotheses such as nested loops, large literal allocations, repeated calls or blocking work inside async functions. Application CPU, peak memory, startup, database latency, GPU usage, network performance and the user's multi-gigabyte JARVIS project were not benchmarked. Those require a representative workload and a separately authorized environment.
