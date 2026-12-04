# Resource requirements

The base release uses Python 3.13 and its standard library. It starts on demand, reads selected evidence and exits. CPU execution is sufficient. The package includes synthetic examples, a compact advisory extract and a reference index. No GPU, background daemon or downloaded vulnerability database is required.

| Measured release artifact | Size |
|---|---|
| Wheel | 63,696 bytes |
| Sum of uncompressed wheel entry sizes | 160,412 bytes |
| Peak traced Python allocation during the fixture evaluation | 529,511 bytes |
| Input across the 26 labeled finding cases | 3,313 bytes |

The measured SHA-256 for the wheel is `bad502535908e0a2756ef7b7e391c718909d8b71b8bd3acd6da5e3c1906f840f`. Verification installed it into a fresh environment, imported it with Python isolated mode, ran discovery and all packaged cases, and compared the packaged module and fixture bytes against the working source. The environment contained only the SENTINEL distribution. Filesystem allocation overhead, Python itself and bytecode caches are additional to the payload.

| Per-task budget | Default | Hard maximum |
|---|---:|---:|
| Files | 120 | 250 |
| Bytes per file | 256,000 | 512,000 |
| Aggregate input bytes | 4,000,000 | 8,000,000 |
| Traversed entries | 3,000 | 8,000 |
| Retained findings | 96 | 96 |
| Bounded records | 800 | 3,000 |

The tool stops on a breached hard resource limit and returns a partial report with prior completed evidence where available. Free-form request context has the shared 100,000-character serialized envelope limit. Model attempts are additionally capped by task request, host retries and deadline. HTTPS provider responses have a two-megabyte transport limit. A configured OSV provider accepts at most ten outbound requests and holds its bounded cache in memory. A project-specific source analysis cache can retain up to 32 entries for reuse when file hashes match.

Use narrower file selections or byte snapshots for larger repositories. The audit skips common dependency environments and build trees. Installed Python metadata can be supplied explicitly as approved METADATA snapshots. Limits apply within a task. Production admission control, process-level CPU and memory limits, and preemption of stuck platform I/O remain host responsibilities. [Evaluation results](EVALUATION_RESULTS.md)
