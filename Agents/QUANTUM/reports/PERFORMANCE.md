# Performance

Measured on Intel Core Ultra 5 225H (14 logical CPUs), 15.5 GB RAM, Windows 11, Python 3.13.14, with other applications running (about 2.8 GB RAM free). Single runs unless stated, so expect ±30% variation.

## Start-up

| Step | Time |
|---|---|
| `import quantum` (lazy package; discovery and health need no pandas) | 0.002 s |
| Import of the agent (pandas, SciPy, scikit-learn) | 1.0 s warm |
| `python -m quantum --health` (new process) | 1.6 s |
| **First-ever import after installation** | **87 s** (one-time bytecode compilation and antivirus scanning of new binaries; second run 1.8 s) |
| Training child-process start (fresh interpreter + imports) | about 1.5 s per job |

## Tasks (in-process latency reported by `usage.elapsed_ms`)

| Task | Time |
|---|---|
| Explore 200 rows × 6 columns (quality, describe, correlations, 7 chart specs) | 0.11–0.14 s |
| Quality audit, 200 rows | 0.06 s |
| Explore 200,000 rows × 4 columns (8.6 MB CSV) | 4.6 s |
| Same with `max_rows` 50,000 (seeded reservoir sample) | 2.1 s |
| Train, 500 rows, 7 candidates + baseline, 5-fold CV, isolated child | 3.6–6.6 s (5 seeds); child peak RSS 173 MB |
| Benchmark, 8 items × 1 mock model | < 0.1 s (provider latency excluded) |
| Full test suite (167 tests) | 108 s |
| Evaluation suite | about 70 s (statistical simulations 20 s, ML runs 39 s) |

## Memory

Parent process after imports: about 160 MB; about 205 MB after a 200k-row analysis. Training child: about 173 MB peak for 500 rows. Training memory was not measured on larger datasets; the 1.5 GB default limit is enforced by the watchdog, not inferred from this figure.

## API usage

Deterministic tasks use 0 model calls and 0 tokens. Model-assisted routing, objective parsing and research use 1 call (at most 2 with one repair). Benchmarks use exactly items × models calls (plus explicit rate-limit retries, counted).

## Efficiency choices

- Lazy imports for discovery.
- Chunked CSV reading with full-pass missing counts.
- At most 500 marks per chart.
- Permutation importance on at most 3,000 test rows and partial dependence on 2,000.
- Mutual information on at most 20,000 rows.
- Kernel SVM and kNN excluded for large n.
- Random forests use the budget's worker count; native thread pools capped with threadpoolctl.
- Training time is checked between candidates and enforced by the child-process watchdog.

## Live model (qwen2.5:1.5b, Ollama 0.40.19, CPU only)

| Call | Latency |
|---|---|
| Short benchmark prompt (35–60 tokens in, 3–27 out) | median 0.34 s (0.18–1.5 s) |
| Research explanation (529 in, 88 out) | about 10 s end to end, including process start |
| Plain model answering from a pasted CSV (1,785–5,307 tokens in) | median 20 s (400-token answers) to 40 s (1,500-token answers); up to 120 s |
| QUANTUM answering the same questions deterministically | median 0.07–0.09 s, 0 model calls |

Modern Standby (laptop sleep) interrupted two live runs. Timers keep counting during sleep, so on wake the per-call timeout or task deadline had expired. Keep the machine awake for long runs.

## Not measured

Cloud-provider latency; datasets above 200k rows; multi-user concurrency inside JARVIS.
