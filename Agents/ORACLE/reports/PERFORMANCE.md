# Performance measurements

One Windows run on Python 3.13.14 used small in-memory synthetic documents and deterministic verification. The measurement script includes parsing of the request, research planning, fixture discovery, evidence checks and report assembly in each case's elapsed time.

| Measurement | Observed |
| --- | ---: |
| Median end-to-end latency across 30 reference cases | 0.665 ms |
| Maximum end-to-end latency in that run | 4.625 ms |
| Total fixture search calls | 97 |
| Total registered tool invocations | 386 |
| Model submissions and model tokens | 0 |
| Synthetic index size | 12 documents, 1,200 passages, 59,960 characters |
| Index construction with Python allocation tracing enabled | 41.788 ms |
| Peak traced allocation during construction | 1,418,420 bytes |
| Median lookup over 100 queries | 0.0073 ms |
| Slowest lookup in that set | 0.0328 ms |
| One live RFC retrieval and verification | 0.852311 s |

Index timing covers a warmed interpreter. Traced allocation excludes input objects already allocated and native process overhead. The live measurement reflects one page on one connection. PDF parsing, cold command startup, remote model latency and provider outage tails can be substantially different. No speedup against another agent was measured. [Measurement data](measurements.json) · [Live run](live_smoke.json)

## Resource controls

Source metadata and exact text hashes support deduplication. Per-task query caching and visited URLs prevent repeat work. Search and document caps apply separately, with up to three concurrent public document reads. Tool and model budgets count attempts. Context selection bounds the text that can enter the model.

Short-lived PDF and Office workers start only for those formats. Core installation has no third-party dependencies. The delivered wheel is 59,181 bytes. Its SHA-256 is `db12e33dff1568b1d28c56c93a176bace7f8e376b17dd674cb38f7f67834f056`. Smoke testing used a fresh Python 3.13 environment, installed that wheel offline and invoked its console entry point outside the source checkout.
