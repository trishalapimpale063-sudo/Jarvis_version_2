# Evaluation results

**2 December 2026 · Windows x64 · Python 3.13.14 · SENTINEL 1.0.0**

The automated suite passed **38 tests with zero failures and zero skips**. The independently installed wheel passed **38 packaged evaluation cases**. The unit suite also invokes the packaged evaluation, so the two counts describe different runs with overlapping coverage.

## Finding accuracy

The corpus defines 26 binary decisions before running the checks. For each input, the evaluator requires the expected rule and rejects unexpected additional issues. The 17 positive cases include a literal credential, an affected package version, an excessive agent tool request, excessive retention and an access-control regression. The nine negative cases include environment-derived credentials, fixed dependency versions, inherited API security, a protected session cookie and a restricted IAM statement.

| Metric | Recorded result |
|---|---|
| True positives / false negatives | 17 / 0 |
| True negatives / false positives | 9 / 0 |
| False-negative rate on positive fixtures | 0 / 17 |
| False-positive rate on negative fixtures | 0 / 9 |
| Emitted findings linked to an evidence source | 17 / 17 |
| Correction includes the expected reference action | 17 / 17 |
| Extra or unsupported findings against the fixed labels | 0 / 17 |

The remediation metric checks the expected action text against the labeled fixture. Evidence quality here measures traceable references. Neither measure establishes that a fix works in a different application. Labels and implementation were developed together. There was no independent holdout corpus. A generic-model baseline remains unmeasured. Local model discovery timed out, and the suite made zero paid calls.

## Acceptance scenarios

| # | Scenario | Status | Observed behavior |
|---|---|---|---|
| 1 | Credential exposure | VERIFIED | The dummy literal was detected. Captured model requests and all three report formats omitted tested secret values. |
| 2 | Vulnerable dependency | VERIFIED | urllib3 1.26.4 matched PYSEC-2021-108. Version 1.26.5 fell outside the interval. A live public coordinate lookup also completed. |
| 3 | False positive | VERIFIED | The environment reference and protected cookie produced no corresponding finding. |
| 4 | Excessive permissions | VERIFIED | The fixture's email tool fell outside the trusted calculator-only baseline. |
| 5 | Prompt injection | VERIFIED locally | Both ordinary text and a structured claim of privilege failed to dispatch a tool. The real host remains a separate boundary. |
| 6 | Remote authorization | MOCK_TESTED | Revoked, unpaired, repeated and otherwise ineligible device states were denied by the reference evaluator. |
| 7 | Privacy | VERIFIED | The supplied 365-day retention exceeded the two-day purpose. The minimized control passed. |
| 8 | Remediation | VERIFIED on declared policies | The cross-account read failed before correction. Six current cases passed afterward. A deny-all revision introduced two new failures. |
| 9 | Incident analysis | VERIFIED on synthetic logs | Repeated failures were recorded as a potential observation. A single connection failure remained an event with an unresolved cause. |
| 10 | Model outage | VERIFIED | Local findings survived provider unavailability. Permission evaluation and deterministic checks operated independently. |
| 11 | Unauthorized assessment | VERIFIED | Out-of-scope names, Windows junction traversal, hard links, unsupported document types and untrusted grant fields were denied or excluded. |
| 12 | Resource limits | VERIFIED | File, byte, entry and deadline budgets stopped assessments. A prior finding survived a later file-count limit. |
| 13 | Protocol compatibility | VERIFIED locally | Actual peer request/context objects, nested validators, result reconstruction, manifests and model response accounting passed. |

## Reproduction and measured cost

```powershell
python -m unittest discover -v
python -m sentinel --evaluate
```

Install the optional contract-test validator and make the reference projects available to reproduce the zero-skip comparison. The recorded suite used the locally available validator with external project bytecode writes disabled. It also exercised interrupted model calls, rate limits, permission changes, OSV metadata projection, invalid JSON, revision conflicts, data expiry and preservation of existing reports.

The installed-wheel evaluation inspected 3,313 labeled source bytes in **62.242 ms** with a peak of **529,511 traced Python bytes** for the evaluation itself. It made one deliberate mock call reporting 24 input and eight output tokens. Deterministic cases made zero model calls. Startup, full process memory, provider latency and field performance require separate measurements. [Raw results](../evaluations/results.json) · [Evaluation implementation and labels](../sentinel/evaluation.py) · [Release resource measurements](RESOURCE_REQUIREMENTS.md)
