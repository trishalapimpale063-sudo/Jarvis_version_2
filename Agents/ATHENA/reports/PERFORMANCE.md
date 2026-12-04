# Performance and cost

The recorded run evaluated 23 cases sequentially on this Windows laptop under Python 3.13.14. Elapsed time comes from the public entry point's monotonic timer. The test suite and packaging checks also ran during this measurement.

| Metric | Measured value |
|---|---:|
| Median task latency | 667.53 ms |
| Longest task | 947.33 ms |
| Sum of task latencies | 11,167.19 ms |
| Recorded academic tool invocations | 22 |
| External model requests | 0 |
| External model tokens | 0 |
| Installable wheel, excluding dependencies | 74,737 bytes |

Simple lessons, unit calculations and planning run in the parent process. Symbolic tasks and parsers pay a fresh process startup cost for cancellation and resource isolation. SQLite FTS5 supports small local indexes. The formula table stays in memory and the packaged curriculum catalogue loads on first use. The agent loads no foundation model or vector database.

Each task carries a deadline, model-call limit and output-token budget. Rate-limit retries consume the same call budget. Provider-reported tokens are counted separately from calls. Standalone HTTP operations have bounded response reads and transport timeouts. An injected provider remains responsible for accounting for any internal retries and terminating its own network work.

These figures describe this run and its original fixtures. They do not characterize large documents, simultaneous users, model inference or host rendering. [Per-case timings](../evaluations/results.json)
