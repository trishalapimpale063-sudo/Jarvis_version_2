"""
core/routines/schedule.py — when a routine runs next, from what the user said.

Understood forms (local time):
    every 30 minutes | every 2 hours                       interval (at least 5 minutes)
    daily 08:00 | every day at 8am | each morning at 7:30   cron "M H * * *"
    weekdays at 7:30 | weekends at 10                       cron "M H * * 1-5" / "M H * * 0,6"
    every monday at 9 | mondays and thursdays at 18:00      cron "M H * * 1" / "M H * * 1,4"
    once 2026-12-24 09:00 | tomorrow at 9                    one run
    0 8 * * 1-5                                             a 5-field cron expression

Schedule types and the run/next-run model follow OpenJarvis's scheduler (https://github.com/open-jarvis/OpenJarvis),
src/openjarvis/scheduler/scheduler.py, Apache License 2.0 (see THIRD_PARTY_NOTICES.md). Changes for JARVIS:
natural phrases, and a small built-in cron so no extra package (croniter) is needed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_INTERVAL = 5 * 60
_DAYS = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}


class BadSchedule(ValueError):
    pass


@dataclass
class Spec:
    kind: str          # interval | cron | once
    value: str         # seconds | cron expression | ISO local datetime
    text: str          # how to say it back

    def next_after(self, now: datetime) -> datetime | None:
        if self.kind == "interval":
            return now + timedelta(seconds=float(self.value))
        if self.kind == "once":
            at = datetime.fromisoformat(self.value)
            return at if at > now else None
        return next_cron(self.value, now)


# ── cron ────────────────────────────────────────────────────────────────────
def _field(text: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            step = int(s)
            if step < 1:
                raise BadSchedule("cron step must be 1 or more")
        if part in ("*", ""):
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = b = int(part)
        if not (lo <= a <= hi and lo <= b <= hi and a <= b):
            raise BadSchedule(f"cron value {part} is outside {lo}-{hi}")
        out.update(range(a, b + 1, step))
    return out


def parse_cron(expr: str):
    parts = expr.split()
    if len(parts) != 5:
        raise BadSchedule("a cron expression has 5 fields: minute hour day month weekday")
    for name, n in _DAYS.items():
        parts[4] = re.sub(rf"(?i)\b{name}\w*", str(n), parts[4])
    minute, hour, dom, month, dow = (_field(p, lo, hi) for p, (lo, hi) in
                                     zip(parts, ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))))
    if 7 in dow:
        dow = (dow - {7}) | {0}
    return minute, hour, dom, month, dow, parts[2] == "*", parts[4] == "*"


def next_cron(expr: str, now: datetime) -> datetime | None:
    minute, hour, dom, month, dow, any_dom, any_dow = parse_cron(expr)
    day = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    start_minute = day
    for _ in range(366 * 2):
        wd = (day.weekday() + 1) % 7                     # cron: Sunday = 0
        dom_ok, dow_ok = day.day in dom, wd in dow
        # Standard cron: when both day fields are restricted, either may match; otherwise both must.
        day_ok = day.month in month and ((dom_ok or dow_ok) if not any_dom and not any_dow else (dom_ok and dow_ok))
        if day_ok:
            for h in sorted(hour):
                for m in sorted(minute):
                    cand = day.replace(hour=h, minute=m)
                    if cand >= start_minute:
                        return cand
        day = (day + timedelta(days=1)).replace(hour=0, minute=0)
    return None


# ── natural phrases ─────────────────────────────────────────────────────────
def _clock(text: str) -> tuple[int, int] | None:
    t = text.lower().replace(".", ":")
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", t)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        if not (1 <= h <= 12 and mi <= 59):
            raise BadSchedule(f"{m.group(0)} is not a time of day")
        return (h % 12 + (12 if ap == "pm" else 0)), mi
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if not (h <= 23 and mi <= 59):
            raise BadSchedule(f"{m.group(0)} is not a time of day")
        return h, mi
    m = re.search(r"\bat\s+(\d{1,2})\b(?!\s*(?:min|hour|day|:))", t)
    if m and int(m.group(1)) <= 23:
        return int(m.group(1)), 0
    named = {"midnight": (0, 0), "morning": (8, 0), "noon": (12, 0), "midday": (12, 0), "afternoon": (15, 0),
             "evening": (19, 0), "night": (21, 0)}
    for word, hm in named.items():
        if re.search(rf"\b{word}\b", t):
            return hm
    return None


_FULL = {"sunday": 0, "monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4, "friday": 5, "saturday": 6}


def _weekdays(t: str) -> list[int]:
    out = []
    for full, n in _FULL.items():
        if re.search(rf"\b(?:{full}|{full[:3]})s?\b", t):
            out.append(n)
    return sorted(set(out))


def parse(text: str, now: datetime | None = None) -> Spec:
    now = now or datetime.now()
    raw = (text or "").strip()
    t = raw.lower()
    if not t:
        raise BadSchedule("say when, for example: every weekday at 8am")
    if re.fullmatch(r"[\d*/,\-a-z]+(\s+[\d*/,\-a-z]+){4}", t) and re.match(r"[\d*]", t):
        parse_cron(t)
        return Spec("cron", t, f"cron {t}")
    m = re.search(r"every\s+(\d+)?\s*(minute|min|hour|hr)s?\b", t)
    if m:
        n = int(m.group(1) or 1)
        secs = n * (60 if m.group(2).startswith("min") else 3600)
        if secs < MIN_INTERVAL:
            raise BadSchedule("routines run at most every 5 minutes")
        return Spec("interval", str(secs), f"every {n} {'minute' if secs < 3600 and m.group(2).startswith('min') else 'hour'}{'s' if n != 1 else ''}")
    clock = _clock(t)
    m = re.search(r"\b(?:once|on)?\s*(\d{4}-\d{2}-\d{2})(?:[ t](\d{1,2}:\d{2}))?", t)
    if m:
        at = datetime.fromisoformat(m.group(1) + " " + (m.group(2) or (f"{clock[0]:02d}:{clock[1]:02d}" if clock else "09:00")))
        if at <= now:
            raise BadSchedule("that time has already passed")
        return Spec("once", at.isoformat(timespec="minutes"), f"once on {at:%a %d %b %Y at %H:%M}")
    if re.search(r"\b(today|tonight|tomorrow)\b", t) and "every" not in t and not re.search(r"\bdaily|each\b", t):
        h, mi = clock or (9, 0)
        at = now.replace(hour=h, minute=mi, second=0, microsecond=0) + timedelta(days=1 if "tomorrow" in t else 0)
        if at <= now:
            raise BadSchedule("that time has already passed")
        return Spec("once", at.isoformat(timespec="minutes"), f"once on {at:%a %d %b at %H:%M}")
    if clock is None:
        raise BadSchedule("say a time too, for example: every weekday at 8am")
    h, mi = clock
    days = _weekdays(t)
    names = {n: full.capitalize() for full, n in _FULL.items()}
    if re.search(r"\bweekdays?\b", t) and not re.search(r"\bweekends?\b", t):
        dow, said = "1-5", "every weekday"
    elif re.search(r"\bweekends?\b", t):
        dow, said = "0,6", "every weekend day"
    elif days:
        dow = ",".join(str(d) for d in days)
        said = "every " + " and ".join(names[d] for d in days)
    elif re.search(r"\b(daily|every\s*day|each\s*day|every\s+(?:morning|evening|night|afternoon)|each\s+(?:morning|evening|night))\b", t):
        dow, said = "*", "every day"
    else:
        raise BadSchedule("say how often, for example: daily at 8am, every Monday at 9, every 2 hours")
    return Spec("cron", f"{mi} {h} * * {dow}", f"{said} at {h:02d}:{mi:02d}")
