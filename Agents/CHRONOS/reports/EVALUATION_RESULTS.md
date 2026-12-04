# Evaluation results

**CHRONOS 1.1.0 passed 43 of 43 regression tests on Python 3.13.14 on 2 December 2026.** The full run took 10.75 seconds with zero skips. Fourteen acceptance scenarios used controlled projects and clocks. The fifteenth exercised the actual installed specialist contracts. [Machine-readable results](../evaluations/results.json)

| Scenario | Result | Observation |
|---|---|---|
| 1. Complex planning | MOCK_TESTED | The application objective produced six tasks with named owners, dependencies, outputs and acceptance checks. |
| 2. Circular dependencies | VERIFIED | A loop was rejected. The public adapter identified the circular dependency in its response. |
| 3. Parallel scheduling | VERIFIED | Independent roots shared a start and the CPM fixture gave 120 estimated minutes. A separate independent occupancy check validated all slots and CPU allocations minute by minute across 25 seeded nine-task graphs. |
| 4. Approval | VERIFIED | The action stayed in WAITING_APPROVAL. Altered arguments, another target, an empty tool grant and expired approval all failed the dispatch check. |
| 5. Interruption | VERIFIED locally | A child process exited abruptly inside an open write transaction. The partial write rolled back, the earlier claim survived and the expired attempt required reconciliation. |
| 6. Duplicate external action | MOCK_TESTED | Twelve concurrent dispatch requests produced one grant. Reopening the database preserved the reservation. A fixture provider receipt enabled verification after restart. |
| 7. Failed dependency | VERIFIED | Required dependents became BLOCKED. A separately declared optional edge permitted progress after terminal failure. |
| 8. Reminder persistence | VERIFIED locally | The persisted reminder produced one local inbox entry after reopening. A forced error rolled back both entry and schedule. Daily recurrence produced a distinct receipt for the next day. |
| 9. Time zones | VERIFIED | Kolkata 14:30 and UTC 09:00 identified the same instant. The New York spring gap skipped the nonexistent local occurrence. |
| 10. False completion | VERIFIED | A success claim without criterion evidence stayed in VERIFYING. Missing or mismatched immutable artifact bytes did not pass the verifier. |
| 11. Model outage | VERIFIED locally | Validation, scheduling and state inspection worked offline. Unavailable or invalid model output produced a qualified template fallback. |
| 12. Resource limits | VERIFIED | Workspace limits held across projects. A trusted minimum API reservation prevented a second claim even when the task had declared zero cost. |
| 13. Cancellation | VERIFIED locally | Cancelled projects admitted no new claims. In-flight attempts retained their reservations pending reconciliation. |
| 14. Multi-agent coordination | MOCK_TESTED | Five fixture specialists returned attempt-bound receipts. The final report included their independently checked fixture outputs. |
| 15. Shared protocol | VERIFIED | All nine peer implementations accepted the serialized response. ATLAS and TITAN validated nested output. The peer gateway usage fixture also passed. |

## Measured coverage

- Ten deterministic templates produced ten valid workflows. All 27 fixture tasks had a specialist, output, positive effort estimate and acceptance criteria. This measures structural coverage on the fixtures.
- Twelve concurrent task claims yielded one winner. A restored SQLite backup preserved verified work. Version 1 and version 2 migration fixtures reached schema version 3. A running effect from version 2 required reconciliation and fresh approval before retry.
- Tests checked overlapping and fully booked calendar windows, scoped calendar reads, paused and snoozed reminder edits, distinct daily and weekly activity, and preserved rest between adjacent study windows.
- The installed wheel passed the portable evaluator from outside the source tree. The console entry point returned version 1.1.0. The packaged scheduler finished the four-task software fixture at 10:20 UTC and the calendar example returned two free intervals.
- The 14-scenario portable run made zero model calls and performed zero external actions. A separate local HTTP fixture exercised request formatting, model discovery and provider-reported usage. Real provider billing was unavailable.
- The generated DAG tests checked 225 scheduled tasks. In the false-completion fixture there were zero unsupported successful transitions. These sample counts do not establish a production error rate.
- The review suite checks the native desktop task-step constructor shape without importing or starting the desktop application. Production integration needs a separate host acceptance run.

Run `python -B -m evaluations.run` from the source root with the contract-tests extra and installed peers. Run `python -m chronos --evaluate` for the portable fixtures. A live generic-model comparison is BLOCKED pending an authorized provider and an equivalent baseline configuration. No comparative quality claim is made.

