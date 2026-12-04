# Operations capabilities

| Capability | Evidence classification | Available interface |
|---|---|---|
| Task decomposition | VERIFIED for offline recipes, MOCK_TESTED for model proposals | Quick task, software delivery, software review, research, study, business, data, defensive review, documents and recurring reports |
| Scheduling and prioritization | VERIFIED | DAG checks, user priority, weighted tie breaks, CPM, non-preemptive resource windows, cumulative budgets, conflict detection, limited recurrence and study breaks |
| Project oversight | VERIFIED | Versioned scope, milestone membership, change impact, risk register, worker leases, acceptance criteria and project closure |
| Recovery and verification | VERIFIED on local synthetic projects | Fenced attempts, budget reservations, independent evidence, checkpoints, reconciliation and cancellation |
| Coordination | MOCK_TESTED end to end | Host-owned specialist handoffs, authenticated-result adapter, native record conversion and a consolidated status report |
| Productivity | VERIFIED locally | Explicit reminder creation, editing, pause, resume, cancellation and snooze. One-shot delivery to the scoped local inbox. Daily and weekly briefings include verified work, failed attempts, blocking tasks and reported usage inside their lookback windows. |
| Calendar | VERIFIED locally | An authorized snapshot or injected reader returns free intervals. Scheduling and simulation combine these intervals with task dependencies, work windows, resource limits and supplied bookings. |
| External services | PARTIAL | Mail, GitHub and file operations have scoped proposal interfaces. Live account changes require a host implementation. |
| Reporting | VERIFIED locally | JSON and Markdown output, observed queue waits, task counts, stage durations, retry counts, resource counters and evidence-based recommendations |
| Operational knowledge | VERIFIED locally | Small bundled collection with original method notes, source identifiers, applicability, publication information and reference terms |

The software fixture is suitable for project, validation, schedule, simulation and critical-path modes. Dates and resource demand remain user-controlled inputs. The local inbox runs on demand. Cloud delivery, calendar sync and production specialist execution are covered in [remaining limitations](REMAINING_LIMITATIONS.md).

## Readiness against the project brief

| Brief sections | Current evidence |
|---|---|
| 1–8 and 40, identity, protocol, discovery, modes and coordination | The package runs independently. Mock and injected gateways pass the tests. The nine installed peer contracts accept the shared envelope. |
| 9–17, planning and scheduling | Ten templates produce valid task graphs. Regression tests check priority, cyclic graphs, conditional branches, slack, budgets, capacity and calendar windows. |
| 18–24, state, queue, verification and recovery | SQLite transactions persist claims and one-use dispatch grants. Tests cover competing workers, interruption, backup restore, evidence checks, failed dependencies and cancellation. |
| 25–30, productivity and services | The local reminder inbox, schedule proposals and scoped briefings run offline. External accounts and native notifications require a host adapter. |
| 31–39, analysis, reporting, storage and memory | Reports expose verified deliverables, measured stage durations, retries, blocked dependencies and scoped events. Revision approval, evidence retention and opt-in memory have local tests. |
| 41–52, packaging, evaluation and delivery | The CLI, wheel, knowledge data and engineering reports are present. All 15 acceptance scenarios have recorded results. Real provider quality, billing and production dispatch still require a live environment. |

