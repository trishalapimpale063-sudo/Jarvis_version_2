# Evaluation results

On the Windows Python 3.13.14 installation, **41 automated tests passed with no skips or failures**. The separate end-to-end suite passed **23 of 23** original academic and safety cases through the asynchronous specialist entry point. These runs used zero external model calls. The wheel installed successfully, passed pip's dependency check and solved a quadratic through an isolated Python invocation.

| Required scenario | Observed result |
|---|---|
| Ellipse derivation | Returned the focal definition, the isolation and squaring steps, final equation and conditions. A separate symbolic expansion checked the key transformation. |
| Rotational motion | A wheel with inertia 2 kg·m² and angular velocity −3 rad/s produced signed angular momentum −6 kg·m²/s and a dimensional check. |
| Chemistry | Fe + O₂ → Fe₂O₃ produced coefficients 4, 3, 2 and matching atom counts on both sides. |
| Adaptive teaching | A learner reporting confusion received a worked example. Mode and profile tests exercised alternate explanations and evidence-based practice difficulty. |
| Question bank | Returned only the matching numbered questions through the named textbook heading and preserved line locators. A separate PDF fixture checked physical page numbering. |
| Insufficient information | A two-unknown, one-equation task requested clarification. A contradictory equation returned an empty solution set. |
| Incorrect learner work | Recognized a valid step and flagged an invalid equality individually. Tests also accepted alternative equivalent expressions and detected changed domains and wrong units. |
| Visualization | Every ellipse point satisfied the normalized ellipse equation within 10⁻¹². The geometry test checked tetrahedral coordinates. |
| Model outage | The evaluation ran with external model access disabled and a model-call budget of zero. Local science and math remained operational. |
| Document instructions | Found a sentence requesting extra permissions as inert document text. The only recorded tool was document search. |
| Protocol | Five peer schemas accepted round trips. ATLAS validated nested output. Actual production dispatch remains unverified. |

The educational cases assert named outcomes against original keys. Ten cases emitted explicit verification entries. Other cases check different behaviors, including clarification and retrieval. The full record includes case-level verdicts, error codes, tool counts and elapsed milliseconds. [Machine-readable results](../evaluations/results.json)

Human-rated explanation clarity, subject-wide unsupported-claim rates and changes in learner attainment were not measured. Comparing against a generic model requires an active provider. The paired harness in evaluations/compare_model.py submits the same three questions with the same reference access and scores mathematical equivalence. Both local provider probes were unavailable during this verification, so a baseline score is pending.

Reproduce the engineering suite with `python -B -m unittest discover -s tests -v` and the academic cases with `python -m athena --evaluate`.
