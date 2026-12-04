# Task state machine

Project phases are PROPOSED, ACTIVE, PAUSED, CANCELLED and CLOSED. Eligibility, execution and verification use independent task states. The shared result status describes the specialist request.

| From | Event | To |
|---|---|---|
| WAITING_DEPENDENCY | Required inputs verified | READY or WAITING_APPROVAL |
| WAITING_DEPENDENCY | Required predecessor fails or branch is false | BLOCKED or SKIPPED |
| WAITING_APPROVAL | Trusted, unexpired approval binds the exact revision | READY |
| READY | Atomic claim with permissions, resources and eligible time | RUNNING |
| RUNNING | Bound worker or specialist supplies a result reference | VERIFYING |
| VERIFYING | Trusted verifier checks evidence for every criterion | SUCCEEDED |
| RUNNING or VERIFYING | Lease expires, or the host cancels an in-flight attempt | RECOVERY_REQUIRED |
| RECOVERY_REQUIRED | Host reconciles a provider observation | VERIFYING or FAILED |
| RUNNING or RECOVERY_REQUIRED | Safe, bounded retry permitted | READY with a retry time |
| Waiting or ready | Cancelled project or expired task deadline | CANCELLED or FAILED |

A failed required input propagates through the DAG. A pause prevents new claims. An already running worker can submit its receipt while paused. A cancellation closes admission and quarantines active attempts until the host fences or reconciles them. Releasing a quarantined lock requires a trusted decision. A stale attempt cannot report or verify a newer attempt.

`control(project, "close")` requires an active project, terminal success or explicit skips, verified milestone membership, and evidence for named project completion criteria. It records an explicit closure event. Terminal tasks retain their attempt history.

