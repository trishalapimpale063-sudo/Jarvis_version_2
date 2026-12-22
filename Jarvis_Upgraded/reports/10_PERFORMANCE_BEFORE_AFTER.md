# Performance on this Windows laptop

## Installed desktop check

After the suite passed, the [existing desktop shortcut](ultimate-20261221-1949/shortcut.json) launched one responsive instance from the deployed directory. Its dashboard stayed hidden and microphone mute remained set. During [30 one-second samples](ultimate-20261221-1949/shortcut-monitor.json) with the ordinary configuration, the median and p95 were **0.114% and 4.464% CPU**, **258.21 and 258.43 MiB RSS**, 31 threads and no child processes. CPU briefly peaked at 4.8% in the initial period before returning below 0.3%. This timing overlaps delayed background startup. The observation does not isolate the cause. The short-run p95 exceeded the 2% target.

## Controlled benchmarks

**IMPLEMENTED AND AUTOMATED TESTED** for controlled timings. Native idle observation is **IMPLEMENTED AND LIVE VERIFIED** in the isolated configuration described below.

| Comparable process probe | Before | After |
|---|---:|---:|
| Cold import of router and main | 8,321.12 ms | 5,639.45 ms |
| First local route | 99.099 ms | 62.005 ms |
| Warm route median / p95, 100 calls | 0.1066 / 0.3274 ms | 0.1005 / 0.3631 ms |
| Imported process RSS | 106.95 MiB | 108.69 MiB |
| Threads / children | 23 / 0 | 23 / 0 |
| Normalized CPU over one idle second | 0.0% | 0.0% |

The baseline and [repeat](ultimate-20261221-1949/after-import.json) use the same 10-input loop with the first 10 discarded for warm statistics. These are single fresh-process imports, not full cold boots. The small differences in memory and upper-tail routing and the large import difference may reflect filesystem cache and other tasks. They do not prove a general speedup. The original desktop route treated the second profile as a generic app and missed physics notes and the coding folder. The updated routes recognize all three. Cancel remains a direct control upstream of the router.

| New configuration | Median | p95 | Conditions |
|---|---:|---:|---|
| Warm bar show and event processing | 1.087 ms | 1.542 ms | 99 offscreen Qt cycles, first 1.981 ms |
| Local cancellation acknowledgement | 0.206 ms | 0.480 ms | 39 retained samples, no external effect |
| Submission | 0.210 ms | 0.326 ms | 16 requests after text available |
| Agent routing check | 0.010 ms | 0.013 ms | 16 ordinary commands |
| Local intent route | 0.343 ms | 1.272 ms | 16 calls |
| Dry-run tool | 0.047 ms | 0.059 ms | 17 calls to recording-only bus |
| Brain task duration | 2.703 ms | 7.748 ms | 16 dry runs |
| Native idle CPU | 0.107% | 0.329% | Fraction of 14 logical CPUs, 45 one-second samples |
| Native idle RSS | 228.266 MiB | 228.543 MiB | 35 threads, no child processes |
| Heavy batch coordinator CPU | 0.70% | 2.11% | 58 samples, parent only |
| Heavy batch parent / total child RSS | 73.27 / 175.23 MiB | 74.41 / 275.38 MiB | Up to 9 worker or helper processes |

[Offscreen results](ultimate-20261221-1949/ui2.json) use real UI widgets and the task path with dry-run tool effects. [Native startup](ultimate-20261221-1949/native-retap.json) took 4,657 ms including a deliberate 350 ms observation period. This is a separate process with isolated preferences, local-only network policy, indexing and routines disabled and an instrumented mic. Neither idle target is a guarantee for the normal installation. The 45-second window is too short to establish all-day stability.

[Voice fixture](ultimate-20261221-1949/bar-voice.json) measured first frames at 41.76 and 12.53 ms on a substituted stream. The physical 250 ms target is unverified. [Local recognition](ultimate-20261221-1949/speech-bar.json) took about 0.75–0.99 seconds for the nonempty audio fixtures. The [native accessibility check](ultimate-20261221-1949/uia-verified.json) measured a first scan of 170.86 ms, then 143–160 ms on a small controlled window. [Workload samples](ultimate-20261221-1949/batch.json) separate the batch from the desktop process. [Catalogue latency](ultimate-20261221-1949/catalog.json) is not inference time. Actual model response, speech generation, GPU use, network byte totals, visual paint time and desktop tool completion percentiles were not established.

Power profiles cap bar workers at 2, 3 or 4. On battery, Performance drops to Balanced and the other modes use Eco. Low available memory or high process RSS reduces work and pauses observation. The manager samples every 30 seconds. It does not terminate external applications, force garbage collection or unload someone else's Ollama model. Existing diagnostic logs rotate at 2 MB. No leak repair or general model eviction guarantee was demonstrated.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
