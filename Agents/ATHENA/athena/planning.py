from datetime import date, timedelta
from .output import answer


def review(card, quality, previous_days=0, intensity="normal", today=None):
    day = date.fromisoformat(today) if today else date.today()
    scale = {"light": 1.3, "normal": 1, "frequent": 0.8}[intensity]
    interval = (
        1
        if quality == "again"
        else min(
            120, max(1, round((previous_days or 1) * {"hard": 1.25, "good": 2.5, "easy": 4}[quality] * scale))
        )
    )
    due = day + timedelta(days=interval)
    return answer(
        f"Review on {due.isoformat()}.",
        data={
            "card": card,
            "quality": quality,
            "reviewed": str(day),
            "interval_days": interval,
            "due": str(due),
            "reminders": False,
            "intensity": intensity,
        },
    )


def plan(topics, minutes, days=7, start=None, exam=None, needs_review=(), prerequisites=None, unavailable=()):
    first = date.fromisoformat(start) if start else date.today()
    end = first + timedelta(days=days)
    if exam:
        end = min(end, date.fromisoformat(exam))
    if end <= first:
        raise ValueError("Study days must precede the exam.")
    order = []
    deps = prerequisites or {}

    def visit(topic, path):
        if topic in path or len(path) > 16:
            raise ValueError("Prerequisite cycle or excessive depth.")
        if topic in order:
            return
        for need in deps.get(topic, []):
            visit(need, path | {topic})
        order.append(topic)

    for topic in sorted(dict.fromkeys(topics), key=lambda t: t not in needs_review):
        visit(topic, set())
    schedule = []
    count = 0
    for offset in range((end - first).days):
        day = (first + timedelta(days=offset)).isoformat()
        remaining = minutes
        blocks = []
        while day not in unavailable and remaining >= 5:
            length = min(25, remaining)
            topic = order[count % len(order)]
            activity = "learn and check" if count < len(order) else "retrieval practice"
            blocks.append({"topic": topic, "minutes": length, "activity": activity})
            count += 1
            remaining -= length
            if remaining >= 10:
                blocks.append({"minutes": 5, "activity": "break"})
                remaining -= 5
            else:
                break
        schedule.append({"date": day, "blocks": blocks})
    return answer(
        f"Study plan for {len(schedule)} days.",
        data={
            "days": schedule,
            "ordered_topics": order,
            "uncovered": order[count:],
            "daily_budget_including_breaks": minutes,
        },
        assumptions=["Order uses supplied prerequisites and review priorities. Duration is an estimate."],
    )
