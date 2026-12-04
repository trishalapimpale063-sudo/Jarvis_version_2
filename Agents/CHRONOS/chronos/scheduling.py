"""Deterministic algorithms. All arithmetic uses elapsed UTC time."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from .workflow import Workflow, availability_windows, require, stamp

MINUTE = timedelta(minutes=1)


def downstream(w):
    children = {t.id: set() for t in w.tasks}
    for t in w.tasks:
        for p in t.predecessors:
            children[p].add(t.id)
    descendants = {k: set(v) for k, v in children.items()}
    for k in reversed(w.order()):
        for child in children[k]:
            descendants[k].update(descendants[child])
    return children, descendants


def priority(t, w, now, count):
    weights = {
        "importance": 2,
        "impact": 2,
        "risk": 1,
        "urgency": 3,
        "downstream": 1,
        "effort": 0,
    } | w.weights
    days = (stamp(t.deadline) - now).total_seconds() / 86400 if t.deadline else 30
    values = {
        "importance": t.importance,
        "impact": t.impact,
        "risk": t.risk,
        "urgency": max(0, 10 - max(0, int(days))),
        "downstream": count,
        "effort": -t.minutes,
    }
    score = sum(values[k] * v for k, v in weights.items())
    return (-t.priority, -score, t.id)


def critical_path(w):
    tasks, order = w.by_id, w.order()
    children, _ = downstream(w)
    rows = {}
    for k in order:
        start = max((rows[p]["earliest_finish"] for p in tasks[k].predecessors), default=0)
        rows[k] = {"earliest_start": start, "earliest_finish": start + tasks[k].minutes}
    duration = max(r["earliest_finish"] for r in rows.values())
    for k in reversed(order):
        finish = min((rows[c]["latest_start"] for c in children[k]), default=duration)
        start = finish - tasks[k].minutes
        rows[k].update(
            latest_finish=finish, latest_start=start, slack=start - rows[k]["earliest_start"]
        )
    edges = [
        [p, k]
        for k in order
        for p in tasks[k].predecessors
        if rows[p]["slack"] == rows[k]["slack"] == 0
        and rows[p]["earliest_finish"] == rows[k]["earliest_start"]
    ]
    return {
        "unit": "estimated minutes",
        "duration": duration,
        "tasks": rows,
        "critical_dependencies": edges,
        "assumption": "All branches included. Estimates exclude resource waits and calendars.",
    }


def fits(demand, used, caps):
    return all(used.get(k, 0) + v <= caps.get(k, 0) for k, v in demand.items())


def accumulate(total, change):
    for k, v in change.items():
        total[k] = total.get(k, 0) + v


def find_slot(t, earliest, reservations, windows, caps):
    duration = t.minutes * MINUTE
    for left, right in windows:
        begin = max(earliest, left)
        if right - begin < duration:
            continue
        candidates = sorted(
            {begin} | {end for _, end, _ in reservations if begin < end <= right - duration}
        )
        for start in candidates:
            end = start + duration
            overlapping = [(a, b, r) for a, b, r in reservations if a < end and start < b]
            changes = {}
            for a, b, r in overlapping:
                accumulate(changes.setdefault(max(a, start), {}), r)
                accumulate(changes.setdefault(b, {}), {k: -v for k, v in r.items()})
            used = {}
            for point in sorted(changes):
                accumulate(used, changes[point])
                if not fits(t.demand, used, caps):
                    break
            else:
                return start, end
    return None


def available_intervals(windows, busy):
    """Subtract the union of supplied bookings from ordered UTC availability windows."""
    require(type(busy) is list and len(busy) <= 1000, "Supply at most 1000 calendar events.")
    bookings = []
    for event in busy:
        require(isinstance(event, dict) and {"start", "finish"} <= event.keys(), "Invalid booking.")
        a, b = stamp(event["start"]), stamp(event["finish"])
        require(a < b, "Invalid calendar interval.")
        bookings.append((a, b))
    bookings.sort()
    free = []
    for left, right in windows:
        cursor = left
        for start, finish in bookings:
            if finish <= cursor:
                continue
            if start >= right:
                break
            if start > cursor:
                free.append((cursor, start))
            cursor = max(cursor, finish)
            if cursor >= right:
                break
        if cursor < right:
            free.append((cursor, right))
    return free


def schedule(w: Workflow, start: str, outcomes=None, *, busy=None, available_windows=None):
    origin = stamp(start)
    outcomes = {} if outcomes is None else outcomes
    require(
        type(outcomes) is dict
        and set(outcomes) <= set(w.by_id)
        and all(isinstance(v, str) for v in outcomes.values()),
        "Invalid assumed outcomes.",
    )
    windows = sorted(tuple(map(stamp, p)) for p in w.windows) or [
        (origin, datetime.max.replace(tzinfo=UTC))
    ]
    if available_windows is not None:
        free = availability_windows(available_windows, limit=1001)
        windows = [(max(a, c), min(b, d)) for a, b in windows for c, d in free if a < d and c < b]
    if busy is not None:
        windows = available_intervals(windows, busy)
    _, descendants = downstream(w)
    tasks, pending = w.by_id, set(w.by_id)
    reservations, finished, omitted, used, rows = [], {}, {}, {}, {}
    while pending:
        ready = [tasks[k] for k in pending if not pending.intersection(tasks[k].predecessors)]
        t = min(ready, key=lambda t: priority(t, w, origin, len(descendants[t.id])))
        pending.remove(t.id)
        reason = None
        if any(k in omitted for k in t.needs):
            reason = "required predecessor unavailable"
        elif t.when and (t.when["task"] in omitted or outcomes.get(t.when["task"]) != t.when["equals"]):
            reason = "condition unresolved or false"
        elif not fits(t.costs, used, w.budgets):
            reason = "cumulative budget exceeded"
        earliest = max(
            [origin, stamp(t.earliest) if t.earliest else origin]
            + [finished[p] for p in t.predecessors if p in finished]
        )
        slot = None if reason else find_slot(t, earliest, reservations, windows, w.capacities)
        if not slot:
            omitted[t.id] = reason or "no availability window fits"
            continue
        begin, end = slot
        reservations.append((begin, end, t.demand))
        finished[t.id] = end
        accumulate(used, t.costs)
        rows[t.id] = {
            "start": begin.isoformat(),
            "finish": end.isoformat(),
            "resources": t.demand,
            "misses_deadline": bool(t.deadline and end > stamp(t.deadline)),
        }
    return {
        "basis": "proposal",
        "timezone": w.timezone,
        "tasks": rows,
        "unscheduled": omitted,
        "reserved_budget": used,
        "finish": max(finished.values(), default=origin).isoformat(),
    }


def conflicts(start, finish, busy):
    left, right = stamp(start), stamp(finish)
    require(left < right, "Invalid proposed interval.")
    matches = []
    for row in busy:
        a, b = stamp(row["start"]), stamp(row["finish"])
        require(a < b, "Invalid calendar interval.")
        if a < right and left < b:
            matches.append(row)
    return matches


def zone(name):
    return UTC if name == "UTC" else ZoneInfo(name)


def next_occurrence(original, timezone, rule, after):
    """Advance from original wall time. Skip nonexistent times, choose the anchor fold."""
    require(rule in ("once", "daily", "weekly"), "Unsupported recurrence.")
    z = zone(timezone)
    anchor = stamp(original).astimezone(z)
    cursor = stamp(after)
    if anchor.astimezone(UTC) > cursor:
        return anchor.astimezone(UTC).isoformat()
    if rule == "once":
        return None
    step = 1 if rule == "daily" else 7
    days = (cursor.astimezone(z).date() - anchor.date()).days
    i = max(1, days // step)
    while True:
        local = anchor.replace(tzinfo=None) + timedelta(days=i * step)
        candidate = local.replace(tzinfo=z, fold=anchor.fold).astimezone(UTC)
        if candidate > cursor and candidate.astimezone(z).replace(tzinfo=None) == local:
            return candidate.isoformat()
        i += 1
