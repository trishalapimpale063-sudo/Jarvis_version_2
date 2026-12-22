# Benchmark results

The evaluation separates deterministic correctness, routing, mocked integration, local Windows use and live services. Each category has its own denominator. No single intelligence score is inferred.

| Test set | Original host | Engineering repair | Later desktop with voice orb |
|---|---:|---:|---:|
| Formula and rejection cases across ten specialists | 300 / 300 | 300 / 300 | [300 / 300](engineering-evidence/domains-orb.json) |
| Frozen intent set | 21 / 30 | 29 / 30 | 30 / 30 |
| Integration checks | 15 / 15 | 15 / 15 | [15 / 15](engineering-evidence/integration-orb.json) |
| Live paid API tests | None | None | None |

### Deterministic specialists

The [case generator](Jarvis_Upgraded/tools/domain_cases.py) defines ten inputs in each of three difficulty bands per specialist. Each band uses two families with five variations, so repeated formulas contribute multiple rows. The [runner](Jarvis_Upgraded/tools/domain_benchmark.py) compares to independently derived expected values or explicit rejection behavior. The numeric tolerance is 2 × 10⁻⁶ relative and 10⁻⁸ absolute. The records include IDs, inputs, outcomes, expected and actual results, module and elapsed time. The [baseline](engineering-evidence/domains-before.json) and [repaired results](engineering-evidence/domains-after.json) use the same cases. During harness development the NEXUS criterion name, handling of the workflow exception type and QUANTUM's displayed rounding were corrected in the comparison setup. Both editions were scored with the corrected harness.

Every specialist passed all 30 inputs in each edition. The measured set exceeds the requested 95% target. It shows a strong starting point for these calculations and no measured accuracy gain from the host repairs. It cannot establish general reasoning, research quality or reliability on untested inputs.

The [specialist matrix](AGENT_CAPABILITY_MATRIX.md) gives per-agent scope and median time. The [native suite log](engineering-evidence/native.json) records 662 passes and five skips out of 667 tests. The [detailed contract run](engineering-evidence/native-contracts.json) exercises 300 named tests from these packages, with test source and captured assertions. It records 299 passes and one skipped ORACLE document case. These overlap the native suite. The detailed contracts reuse package-authored expectations and are supplementary evidence. The full suite summary does not contain the raw operands of every assertion.

### Intent routing

The [30 English fixtures](Jarvis_Upgraded/tests/fixtures/engineering_routes.json) cover positive build commands, discussion, negation, app requests and specialist selection. The harness calls classify without executing tools, maps its result to a category or ordered agent names, and requires equality. An independent set of negative dispatch tests checks whether a tool could actually run.

| Run | Correct | Median ms | p95 ms |
|---|---:|---:|---:|
| [Baseline](engineering-evidence/routing-before.json) | 70.0% | 0.1211 | 0.7916 |
| [First repair](engineering-evidence/routing-after.json) | 96.7% | 0.3927 | 0.8603 |
| [Current desktop](engineering-evidence/routing-orb.json) | 100% | 0.3043 | 1.0649 |

The initial misses were 02, 03, 04, 06, 07, 08, 11, 12 and 24. The first repair left one miss. “Don't create a user interface just yet” selected MUSE instead of conversation, without starting a project. Later router work corrected that case. The current result includes intervening source changes beyond the UI update. The fixture set is now known and small. A 90% result on an independent representative holdout remains unproven.

### Integration and real use

The [before](engineering-evidence/integration-before.json) and [after](engineering-evidence/integration-after.json) records include fixture code, expectations, captured output, elapsed time and failure details. An empty output field means assertions ran without printing a response. Fifteen collected cases include a parameterized provider test. These use local execution, fixtures and test doubles. They cover routing, tool permissions, cancellation, timeouts, privacy, recovery and coordination.

The [performance report](PERFORMANCE_REPORT.md) separates completed one-worker and two-worker runs from a version mismatch. The [desktop recording](engineering-evidence/orb-preview.gif) uses an isolated Windows Qt session, a local identity answer and simulated streaming timing. Appearance was reviewed against the [Gibrun motion reference](https://dribbble.com/shots/27178111-Gibrun-AI-AI-Chatbot-Animation) for the landing layout, orb, composer movement, waiting indicator, message position and return to the landing view. This was visual inspection. No frame equality test or independent user study was performed.

No live account, microphone, live provider fallback, billable API, human grading panel or model judge was used.
