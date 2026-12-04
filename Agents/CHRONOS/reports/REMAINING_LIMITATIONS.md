# Remaining limitations

| Status | Scope and consequence |
|---|---|
| VERIFIED | The local package, deterministic algorithms, SQLite state and installed specialist contract tests have reproducible evidence in the evaluation report. |
| MOCK_TESTED | Multi-specialist results, external notification receipts, model usage counters and HTTP provider behavior came from controlled fixtures. Local inbox entries were written and verified in temporary databases. |
| PARTIAL | The native task-step adapter covers unconditional dependencies. Host integration must enforce resource budgets, native action classification and identity, and map conditional or optional edges before dispatch. |
| PARTIAL | The model path supports structured decomposition. Offline templates cover known project families. Complex free-text constraints need human review or translation into explicit capacities, windows and verification rules. |
| PARTIAL | Resource planning uses declared, named units. The queue enforces cumulative reservations. Actual CPU, disk, provider pricing and billing require host telemetry. A missing provider usage report leaves actual usage unknown. |
| PARTIAL | Local recurrence supports once, daily and weekly wall times. Reminders need an awake host. A stale backup or an unsupported external idempotency mechanism requires provider reconciliation. |
| BLOCKED | Live OmniRoute quality, production dispatch, cloud calendar sync, external notification delivery and a paid generic-model baseline lacked configured, authorized live test environments. |
| NOT_IMPLEMENTED | Hosted scheduling, native notification delivery, Google/Outlook OAuth, live GitHub/email mutation, distributed locking across databases, a graphical dashboard and automatic production registration. |
| FAILED | Consult the current machine-readable evaluation for any failed test. A synthetic failed task or injected outage represents an expected scenario when the acceptance assertion passes. |

The queue uses one local SQLite database as its coordination boundary. File access is trusted at the OS-user level. Resource keys serialize workers only when every relevant participant uses the same database and keys. The package cannot stop an independently running external provider. A host must fence cancelled workers and verify uncertain effects before disposing of their reservations.

Dates are estimates unless supported by completed events. Weighted progress requires declared task weights. Timestamp differences can be affected by wall-clock adjustments. Use trusted measured stage spans for fine-grained latency analysis. Event and attempt history is retained for audit. Long-lived installations need an operator-managed archive policy and storage monitoring.

