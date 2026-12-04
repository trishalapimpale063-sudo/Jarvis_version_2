# Security capabilities

| Capability | Status | Evidence and coverage |
|---|---|---|
| Independent installation and discovery | VERIFIED | Installed wheel runs with Python 3.13.14. Manifest, console command, module command and packaged evaluation exercised. |
| Shared protocol | VERIFIED | Eight specialist envelopes, actual nested validators and an injected ATLAS gateway. |
| Local source and credentials | PARTIAL | Python AST, literals and fallback secrets, local token patterns, private-key markers, credential-bearing database URLs, logging and unsafe parser indicators. Findings identify context and verification needs. |
| Authentication and authorization | PARTIAL | Session flags, token verification and password-hash indicators, administrative routes, manifest role and ownership controls. |
| API and file handling | PARTIAL | JSON OpenAPI inheritance and anonymous overrides, selected private response fields, Python route error disclosure, archive and serialization indicators. |
| Dependencies | PARTIAL | Static inventories across Python, npm-family and Gradle fixtures. One verified offline advisory and bounded live OSV integration. |
| Deterministic reference policy | VERIFIED | Exact grants, denied unknown or ungranted operations, task/resource isolation, confirmation digest and remote-session regressions. |
| Agent tools and prompt injection | VERIFIED for local boundary | Trusted tool comparisons, structured tool metadata review, unrecognized untrusted content and rejected model tool calls. |
| Threat modeling, privacy and memory review | PARTIAL | Declarative boundary, data-flow and memory controls. Findings distinguish observed settings from inferred impact. |
| Windows, Android, remote and cloud | PARTIAL | Metadata and source-file review, Android manifest, Firestore rules and AWS-style IAM statements. A real Windows classifier was called on synthetic arguments. |
| Incident response and integrity | VERIFIED on fixtures | Bounded JSON Lines, factual observations, inconclusive repetitions, seven-stage response planning and hash comparisons. |
| Remediation and regression | VERIFIED on the supported policy format | Evidence-linked correction, benefit, dependencies, regression and rollback notes. Six fixed permission cases. |
| Optional memory | VERIFIED for local API | Scoped SQLite records, retention on access, correction with optimistic revisions, export and deletion. |
| Model provider | MOCK_TESTED for model behavior | Real HTTP transport exercised against a local fixture. Shared gateway structured calls, budgets, retry and cancellation exercised. |
| Production JARVIS enforcement | NOT_IMPLEMENTED here | The orchestrator owns deployment, authentication, state synchronization, approval and execution. |

**VERIFIED** describes the named executed check. **PARTIAL** identifies a supported subset or incomplete assessment. **MOCK_TESTED** identifies behavior exercised with synthetic providers or identity states. **FAILED** marks an observed unmet assertion, as in the before-correction policy. **BLOCKED** describes a request denied by scope or authority or a check lacking a required external condition. **NOT_IMPLEMENTED** marks an absent capability. These labels describe evidence and delivery status. The wire protocol uses its own canonical lowercase task states.

For declared controls a confirmed result establishes the value in the supplied evidence. Potential findings need implementation or deployment context. The risk rationale states the asset consequence. There is no invented CVSS score, protection percentage or assertion that every unusual event is malicious. [Evaluation results](EVALUATION_RESULTS.md) · [Limitations](REMAINING_LIMITATIONS.md)
