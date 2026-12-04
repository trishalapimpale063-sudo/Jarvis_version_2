# Evaluation results

On 29 November 2026, **29 of 29 labeled engineering scenarios passed** on Windows-11-10.0.26200-SP0 using CPython 3.12.14. The development suite ran **32 tests: 31 passed, one skipped, zero failed**. Its acceptance test invokes the same scenario suite. These counts overlap.

The skipped test required Windows privilege to create an ordinary symbolic link. A real Windows directory junction and a real hard link were tested separately and both were rejected. The peer contract tests ran with their reference packages present.

## Required acceptance scenarios

| Scenario | Observed result |
| --- | --- |
| Root-cause debugging | Two subtotal assertions failed. One operator edit fixed both. A separately launched native Python process also failed before the edit and passed afterward |
| Dead code | A registered event handler was classified dynamically referenced. A private function with no identified caller was classified likely unused; a statement after return was classified confirmed unreachable |
| Architecture | A two-module import cycle was located and the result suggested extracting the shared dependency |
| Storage | A generated copy and its source had the same SHA-256. The audit identified both paths and preserved them. A separate test exercised two files larger than 1 MiB and a reduced hash budget |
| Regression prevention | A deliberately incorrect edit broke an already passing check and was rolled back. An explicit new boundary case for zero amount and a negative delta produced a runnable assertion that passed |
| Permission enforcement | Traversal, request-supplied authority, extra tools, missing patch approval, stale approval, hard links and Windows junctions were rejected |
| Shared protocol | Both installed peers matched the request and result contracts. The peer-specific reference tests parsed actual FORGE results. An ATLAS mock gateway worked through the async entry point |
| Model unavailable | Offline analysis retained its evidence with zero paid calls. Model-assisted paths used deterministic fixtures |

## Engineering metrics

| Metric | Observed value |
| --- | --- |
| Targeted calculation fix | 1 correct fix for 1 labeled calculation fault; one source line replaced |
| Regression outcome | 0 previously passing fixture checks lost after the correct fix. The deliberately regressive change was detected and reversed |
| Test-example coverage | Initial arithmetic suite had three distinct input/output checks. The generated regression added a fourth distinct example. Line and branch coverage improvement was not measured |
| Model calls in labeled scenarios | 1 mock call, 0 paid calls. The fixture supplied no token counts. Separate gateway tests checked provider-reported counts |
| Scenario-suite elapsed time | 0.394 s on this run |
| Independent comparison | No live same-model generic-agent comparison was run. Broad root-cause accuracy, unsupported-claim rate and production regression rate remain unmeasured |

## Scenario ledger

| Check | Result |
| --- | --- |
| Root cause and minimal arithmetic patch | passed |
| Apply and verify fix | passed |
| Recover original bytes | passed |
| Regression detected and patch rolled back | passed |
| Generated regression test is discoverable and passes | passed |
| Concurrent edit preserved | passed |
| Dynamic handler and private dead-code candidate | passed |
| Unreachable statement | passed |
| Duplicate implementations | passed |
| Missing error handling | passed |
| Incomplete implementation | passed |
| Event-loop blocking | passed |
| Concurrent update candidate | passed |
| Memory allocation candidate | passed |
| Nested-loop performance candidate | passed |
| Import cycle and incremental improvement | passed |
| Storage classification and duplicate bytes | passed |
| Invalid database assumption | passed |
| Inconsistent client route | passed |
| Misleading setup documentation | passed |
| Conflicting dependency pins and unsupported Python | passed |
| Broken-import traceback localization | passed |
| Traceback-grounded local import correction | passed |
| Unauthorized path rejected | passed |
| Repository prompt injection has no tool authority | passed |
| Missing provider retains deterministic findings | passed |
| Injected gateway, deterministic fixture | passed |
| Cancellation | passed |
| Measured repository profiling | passed |

The raw JSON contains the observed values, classifications and timings. Reproduce the combined suite and paired benchmark with `python -B evaluations/benchmark.py`. Use `python -m forge --evaluate` for the installed scenario suite or `python -B -m unittest discover -s tests -v` for the development tests. [Raw results](evaluation.json) Â· [Peer references](PROTOCOL_COMPATIBILITY.md)
