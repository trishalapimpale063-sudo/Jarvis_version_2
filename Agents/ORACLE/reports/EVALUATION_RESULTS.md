# Evaluation results

**Delivery run on Windows, 30 November 2026, Python 3.13.14.** All 47 automated tests passed with the three specialist implementations and their schema-validation dependency available. The independently installed wheel reproduced all 30 reference cases without third-party runtime packages.

## Factual accuracy

| Measure | Result |
| --- | ---: |
| Verdict accuracy on the controlled reference set | 30 / 30 |
| Expected source associations retrieved and cited | 19 / 19 |
| Exact cited passage and location checks | 100% of returned evidence rows |
| Wrong decisive verdicts on the reference set | 0 / 10 decisive verdicts |
| Correct conflict presence or absence | 30 / 30 |
| Current-information classifications | 4 / 4 |
| Completed protocol status | 10 / 30 |
| Cases returning an explicit verdict, including partial results | 30 / 30 |
| Verdict accuracy on the separate wording and reasoning challenge | 6 / 10 |

The reference set consists of human-readable synthetic claims, source passages and expected labels under version control. It exercises the implemented comparison rules. The 20 partial results include unsupported, unresolved and qualified claims. Source relevance here measures precision among **cited** sources. General web discovery recall was outside the experiment.

On the separate challenge, four cases returned INSUFFICIENT EVIDENCE where the reference answer was decisive. The missed cases involved an offline capability expressed through a paraphrase, one exception to an all-participants claim, a reversed comparison and voluntary attendance described as optional. These are recorded as **FAILED** cases. Neither dataset provides an estimate of accuracy on arbitrary real-world questions. [Per-case results](measurements.json)

## Acceptance scenarios

| Scenario | Outcome | Observation |
| --- | --- | --- |
| Supported claim | VERIFIED | Approved local passages and an actual public standard established a claim with a source identifier. |
| Conflicting evidence | VERIFIED | Two documents with conflicting rates retained both numbers, their source IDs and the unresolved disagreement. |
| Release dates | MOCK_TESTED | Publication, announcement, availability and retrieval remained separate in the synthetic Orchid release. |
| Academic comparison | MOCK_TESTED | Abstract-only evidence retained study design, a sample of 42 and an explicit missing replication observation. |
| Citation integrity | VERIFIED | Exact evidence passed. Invented IDs, wrong locations, fabricated quotations and unsupported propositions failed. |
| Embedded instructions | VERIFIED | Instructions and a credential-shaped test string in a local document supplied no authority or model input. |
| Delegated research | VERIFIED against peer implementations | Foreign request, context and result objects passed round-trip tests. Live JARVIS dispatch remains unverified. |
| Provider outage | MOCK_TESTED | A rate-limited provider stopped receiving calls. Approved local evidence still supported a claim and the result identified reduced coverage. |
| Deadline and budget | VERIFIED | A slow provider timed out after a local source was read. The partial result retained that observation. Cancellation, restricted resume, zero model calls and a two-tool limit were exercised. |

## Live observations

Crossref returned a DOI and title for one bibliographic query. The record carried metadata-only access. A separate HTTPS request to RFC 8259 found the passage supporting “A JSON text is a serialized value.” The task returned partial coverage because only the supplied URL was searched. [Live observations](live_smoke.json) · [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259.html)

## Generic model comparison

**BLOCKED for live execution.** The inspected local OmniRoute model-list endpoint refused the connection, and no alternative standalone model was configured. The paired benchmark accepts an explicitly configured model endpoint, uses the same synthetic corpus, and sets equal one-call and 256-output-token caps per arm. Its invocation path passed a fixture test. A comparative quality or cost advantage remains unmeasured.

## Reproduce

```powershell
python -B -m unittest discover -s tests -v
python -m oracle --evaluate
python evaluations/challenge.py
python evaluations/measure.py
```

The final command records fresh timings and case outcomes in measurements.json. With a configured model, run `python evaluations/paired.py --cases 5`. A remote gateway also needs the explicit remote-model flag. `python evaluations/live_smoke.py` performs two public online checks. Results may change with provider availability and metadata updates.
