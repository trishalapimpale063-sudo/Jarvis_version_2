"""Your World dashboard data (9 Dec 2026). Everything here is read on this PC; nothing is sent anywhere, except the
weather check, which runs only when the owner presses its button, only in cloud mode, and never opens a browser."""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from sqlite3 import Error as DatabaseError

_TASK = re.compile(r"JARVISReminder_(\d{8})_(\d{6})_[0-9a-f]{6}\.py")
_MESSAGE = re.compile(r"^message = (\".*\")\s*$", re.M)


def reminder_folder() -> Path:
    return Path.home() / ".jarvis" / "reminders"          # where actions/reminder.py writes one script per reminder


def scheduled(folder: Path | None = None, now: datetime | None = None, limit: int = 5) -> list[tuple[datetime, str]]:
    """Upcoming Windows reminders as (when, message), soonest first, read from their scripts (no Task Scheduler query)."""
    folder = folder or reminder_folder()
    now = now or datetime.now()
    found = []
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    for path in entries:
        m = _TASK.fullmatch(path.name)
        if not m:
            continue
        try:
            when = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
            text = _MESSAGE.search(path.read_text(encoding="utf-8", errors="replace"))
            message = json.loads(text.group(1)) if text else ""
        except (OSError, ValueError):
            continue
        if when >= now and isinstance(message, str) and message.strip():
            found.append((when, " ".join(message.split())[:120]))
    return sorted(found)[:limit]


@dataclass(frozen=True)
class Pick:
    reason: str
    title: str
    action: str
    target: int | tuple


def requested(text, name="Jarvis"):
    phrase = " ".join(text.lower().replace("’", "'").split()).strip(" .?!।")
    if name:
        phrase = re.sub(r"^(?:hey |ok |okay )?" + re.escape(name.lower()) + r"[,! ]+", "", phrase)
    phrase = re.sub(r"^(?:please |can you |could you )", "", phrase)
    return phrase in {"brief me", "brief me on my day", "show my day", "what's my day",
                      "what's on my agenda", "what should i focus on", "what should i focus on today",
                      "show my priorities", "open your world", "show my world", "show your world",
                      "आज मुझे क्या करना चाहिए", "मेरा दिन दिखाओ", "ಇಂದು ನಾನು ಏನು ಮಾಡಬೇಕು", "ನನ್ನ ದಿನ ತೋರಿಸು"}


def open_brief(ui):
    panel = getattr(getattr(ui, "_win", None), "_ultimate", None)
    if not panel or not callable(getattr(ui, "ui_event", None)):
        return "Open Your World in the desktop app to review your day."
    if not panel.prefs.world_dashboard:
        return "Your World is switched off in Experience settings."
    ui.ui_event({"type": "open_world"})
    # Keep private task titles out of the chat history and the Live tool response.
    return "Opening Your World on this laptop."


def familiar_pair():
    from core.app_memory import APPS, memory
    if memory.enabled():
        for app, _, visits in memory.top():
            if visits < 2 or APPS[app][1] not in {"editor", "office", "browser", "notes", "design"}:
                continue
            following = memory.next_app(app)
            if following and following != app and APPS[following][0] != "Windows Terminal":
                return APPS[app][0], APPS[following][0]


def picks():
    """Rank up to three suggestions using local records. No model calls or automatic launches."""
    from core import work_queue
    from .notebook import Notebook
    now = datetime.now()
    options, unavailable = [], []
    try:
        for i, item in enumerate(Notebook().priorities()):
            due = datetime.fromtimestamp(item["due"]) if item["due"] is not None else None
            if due:
                minutes = (due - now).total_seconds() / 60
                reason = ("Overdue" if minutes <= 0 else "Reminder") + due.strftime(" · %d %b %H:%M")
                rank = 0 if minutes <= 60 else (3 if due.date() == now.date() else 6)
            else:
                rank, reason = 1 + i, "Open to-do"
            options.append((rank, Pick(reason, item["title"], "Review", item["id"])))
    except (OSError, DatabaseError, ValueError, OverflowError):
        unavailable.append("notes")
    try:
        for i, row in enumerate(work_queue.pending()[:3]):
            if not work_queue.private(row.title):
                options.append((2 + i * 2, Pick("Unfinished research", row.title, "Resume", row.id)))
    except (OSError, DatabaseError):
        unavailable.append("research")
    try:
        pair = familiar_pair()
        if pair:
            options.append((4, Pick("Often used together", " → ".join(pair), "Open both", pair)))
    except (OSError, DatabaseError):
        unavailable.append("app history")
    return [pick for _, pick in sorted(options, key=lambda x: x[0])[:3]], unavailable


def command_for(pick):
    """Recheck stale cards and build commands solely from numeric IDs and known app labels."""
    from core import work_queue
    if pick.action == "Resume" and type(pick.target) is int:
        if any(row.id == pick.target and row.title == pick.title for row in work_queue.pending()):
            return f"resume research #{pick.target}"
    if pick.action == "Open both" and pick.target and pick.target == familiar_pair():
        cmd = "Open " + " then open ".join(pick.target)
        if work_queue.plan(cmd) == [("open_app", {"app_name": app}) for app in pick.target]:
            return cmd
    return ""


def pc_status() -> str:
    parts = []
    try:
        import psutil
        battery = psutil.sensors_battery()
        if battery is not None:
            parts.append(f"battery {battery.percent:.0f}%" + (" (charging)" if battery.power_plugged else ""))
        parts.append(f"memory {psutil.virtual_memory().percent:.0f}% used")
    except Exception:
        pass
    try:
        anchor = Path.home().anchor or "/"
        free = shutil.disk_usage(anchor).free / 1e9
        parts.append(f"{free:.0f} GB free on {anchor.rstrip(chr(92)) or anchor}")
    except OSError:
        pass
    return ", ".join(parts) or "not available"


def specialists_verified() -> tuple[int, int] | None:
    """(verified, total): each specialist's files checked against its reviewed digest, locally.
    None when the Agents folder is not next to JARVIS (nothing to check, which is not the same as failing)."""
    from core.prime.registry import Registry, VERSIONS
    registry, ok = Registry(), 0
    if not Path(registry.root).is_dir():
        return None
    for agent in VERSIONS:
        try:
            registry.package(agent).verify()
            ok += 1
        except Exception:
            pass
    return ok, len(VERSIONS)


def jarvis_status(connection: str, muted: bool) -> str:
    from core import egress
    mode = "local only" if egress.blocks_cloud() else "cloud"
    voice = {"connected": "connected", "connecting": "connecting", "reconnecting": "reconnecting"}.get(
        (connection or "").lower(), connection or "not started")
    return f"AI mode: {mode} · Voice: {voice}" + (" (muted)" if muted else "")


def weather(city: str) -> str:
    """One weather check for the city, on request. Cloud mode only; no browser fallback."""
    from core import egress
    if not city:
        return "Set a weather city in Experience settings."
    if egress.blocks_cloud():
        return "Weather is off in local-only mode."
    try:
        from actions.weather_report import build_report, fetch, locate
        place = locate(city)
        if place is None:
            return f"Could not find a place called '{city}'."
        return build_report(place, fetch(place["latitude"], place["longitude"]), "today")
    except Exception:
        return f"Weather for {city} is unavailable right now."
