# Performance measurements

A warm in-process website task took **1.260 ms median** and **1.973 ms at the 95th percentile** over 30 sequential runs on this host with MUSE 1.1. Each run used the museum brief and a fresh execution context, after one warm-up. Each task used zero model calls. A separate tracing pass measured 42,031 bytes of peak Python allocations for one task. Tracing excludes native allocations and interpreter startup.

The workload includes protocol parsing, brief extraction, candidate selection, token and layout generation, requirement checks and result validation. Browser startup, HTTP, image decoding and artifact writes were outside this measurement. The twelve-case evaluation separately records per-scenario elapsed time and traced peak allocation. [Raw measurements](performance.json) and [acceptance timings](acceptance.json)

The local-model comparison records 15,067 ms for the direct generic prompt and 2,738 ms for MUSE. The provider reported 386 and 66 output tokens respectively. There was one observation per arm, the direct arm ran first, and prompt shape and output length differed. These measurements cannot establish a general latency advantage. [Paired run](model-comparison.json)

To repeat the warm test, run `python -B -m evaluations.profile` from this checkout using the prepared environment. To repeat the local-model comparison, run `python -B -m evaluations.compare --model qwen2.5:1.5b` with the model already available on loopback. The comparison runner never pulls a model.
