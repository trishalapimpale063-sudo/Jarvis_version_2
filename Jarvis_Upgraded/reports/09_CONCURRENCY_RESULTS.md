# Concurrency and recovery

**IMPLEMENTED AND AUTOMATED TESTED** for local concurrency, project guards and independent cancellation. **SIMULATED ONLY** for concurrent voice frames.

| Workload | Outcome | Elapsed |
|---|---|---:|
| QUANTUM and FORGE | Both completed | 4,401 ms |
| QUANTUM, ORACLE and FORGE | All three completed | 4,309 ms |
| Five jobs through two slots | All five completed | 4,795 ms |
| Cancel FORGE during QUANTUM | FORGE cancelled. QUANTUM completed. | See task log |

The [coordinator evidence](ultimate-20261221-1949/specialists.json) uses isolated policy settings, local synthetic inputs and installed native workers. The [40-job run](ultimate-20261221-1949/batch.json) also accepted 25 synthetic 512-sample frames during worker activity. This is a buffer check, not simultaneous real speech recognition.

The bar admits five outstanding jobs. Explicit single-specialist requests go to the existing PRIME desktop adapter on workers, independent of the shared conversational lock. Other conversational turns remain serialized for context safety. The desktop operation guard serializes focus-sensitive and modifying actions. Tool cancellation is cooperative. The task view shows elapsed time, latest reported activity, individual cancellation, bar results and existing project details. Resume uses the project's recovery checks. There is no general pause of arbitrary Windows operations.

The [phase 11 tests](ultimate-20261221-1949/phase11.txt) cover task limits and independent cancellation. The application still has restart checks for interrupted projects. Verification of forced process termination mid-write, actual memory exhaustion, physical voice under load and an external provider outage remains incomplete. No unrelated app was stopped.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
