"""Your World dashboard data (9 Dec 2026). Everything here is read on this PC; nothing is sent anywhere, except the
weather check, which runs only when the owner presses its button, only in cloud mode, and never opens a browser."""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path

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
