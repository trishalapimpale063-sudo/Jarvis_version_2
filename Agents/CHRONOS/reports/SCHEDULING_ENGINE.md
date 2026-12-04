# Scheduling engine

All input instants require an explicit UTC offset. Arithmetic uses UTC, and the workflow preserves the selected IANA zone. Supply an explicit start to reproduce a schedule. Availability intervals are half-open, so adjacent bookings can share a boundary. A task occupies its resources continuously for its estimated duration.

At each step the scheduler considers tasks whose predecessors have been placed or explicitly omitted. It orders candidates first by user priority (5 highest), then by the weighted sum of declared importance, impact, risk, urgency, downstream count and effort, then by task ID. A resource is an integer capacity such as slots, CPU units, memory units or an exclusive resource with capacity one. Choose consistent units for each key. Per-attempt consumables such as API requests or integer currency units use separate cumulative budgets.

The standalone queue can set independent minimum reservations with `Repository.resource_floor` for a specialist, operation or tool. At claim time it reserves the larger of the declared amount and every applicable trusted minimum. Both project and workspace limits must accommodate the result.

The allocator tries the earliest feasible interval at the release time, a resource release or a window opening. An infeasible window, unresolved branch or exhausted budget appears in `unscheduled`. A late finish is flagged. Rerun against revised windows to reschedule. The list scheduler is deterministic and may miss a better arrangement. It does not prove global optimality.

The schedule and simulation modes also accept `busy` event intervals and `available_windows` from a scoped calendar read. The scheduler intersects supplied free time with the workflow windows and subtracts existing commitments. Touching or overlapping bookings cover time only once. An explicitly empty `available_windows` means the calendar offered no time. Calendar inputs constrain the proposal. A host that dispatches later must recheck current availability.

## Critical path

The forward pass calculates earliest start and finish. The backward pass calculates latest start, latest finish and slack. A critical edge joins two zero-slack tasks when the earlier finish equals the later start. The result is an estimate assuming all branches participate. Resource waits and restricted availability appear in the separate practical schedule. A point estimate depends on the user’s duration assumptions.

## Recurrence and availability

Once, daily and weekly rules anchor to local wall time. Spring-forward gaps skip the nonexistent occurrence. A repeated autumn hour follows the anchor fold. `recurring-tasks` expands a bounded horizon into stable, separately reviewable workflow IDs. `study` reserves breaks inside supplied windows. `conflicts` and the optional calendar reader compare approved intervals.

The scheduler does no background work. An awake host must claim due reminders or tasks. After sleep, overdue reminders can be claimed once and the next recurrence advances beyond the current clock. An externally hosted scheduler is necessary for delivery while the local machine is off.

