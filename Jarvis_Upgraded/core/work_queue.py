"""Local plans for everyday commands. Only unfinished research survives restarts."""
from contextlib import closing
from pathlib import Path
import re
import threading
import time
from uuid import uuid4

from core import egress, offline
from core.freefall_tasks import TaskStore
from core.tool_result import ToolResult, Status
from core.web_reader import private

PATH = Path(__file__).resolve().parents[1] / "memory" / "pending_research.sqlite3"
_lock = threading.RLock()
_PREFIX = re.compile(r"^(?:(?:please|can you|could you|would you|i want you to)\s+)+", re.I)
_RESEARCH = re.compile(r"^(?:search(?:\s+for)?|look\s+up|find|google|(?:deep\s+)?research)\s+(.+)$", re.I)
_WEB = r"(?:the\s+)?(?:google|web|internet|online)"
_SOURCE = r"(?:[2-5]|two|three|four|five|several|different|various|multiple|reliable|a few|top)\s+(?:web\s*)?(?:sites?|sources?|pages?|results?|articles?)"
_DETAILS = re.compile(r"\b(?:summari[sz]e|summary|visit(?:ing)?|"
                      r"(?:get|give|gather|collect|find|fetch|bring|tell|provide|read|check|research)\b.{0,55}?\b"
                      r"(?:info(?:rmation)?|facts?|details?|results?|findings?|sources?|websites?|pages?|articles?|about)|"
                      + _SOURCE + r")\b", re.I)
_TAIL = re.compile(r"(?:[.,;]\s*|\s+(?:(?:and\s+)?then|and|also|please|by)\s+)"
                   r"(?=(?:please\s+)?(?:get|give|gather|collect|fetch|bring|tell|provide|read|check|visit(?:ing)?|"
                   r"go\s+(?:to|through)|summari[sz]e|compare|find|extract|research|look\s+(?:through|at))\b)"
                   r"|\s+(?:from|across|using|on|in)\s+(?:the\s+)?" + _SOURCE + r"\b", re.I)
_ACTION = r"(?:open|launch|start|set|remind|show|google|search|look up|research|check(?!\s+(?:the\s+)?" + _SOURCE + r")|list|system status)"
_JOIN = r"(?:and then|then|and|also|after that|next|finally)[, ]+\s*"
_SPLIT = re.compile(r"(?:(?:\s*[,;]\s*|\.\s+|\n+)(?:" + _JOIN + r")?|\s+" + _JOIN + r")"
                    r"(?=(?:please\s+)?" + _ACTION + r"\b)", re.I)
_UNSUPPORTED = re.compile(r"\b(?:if|unless|without|instead|do not|don['’]t|never|only when|except|rather than)\b|"
                          r"(?:\b" + _JOIN + r"|[,;]\s*|\.\s+|\n+)(?:please\s+)?(?:delete|save|write|edit|copy|create|"
                          r"send|post|share|download|upload|install|buy|close|run|type|click|press|message|email|play|move)\b", re.I)
VOICE_TOOLS = {"open_app", "system_status", "reminder", "manage_schedule", "web_search"}
_APP = re.compile(r"[\w +.-]{1,42}")
_SHELL = re.compile(r"\b(?:cmd|powershell|pwsh|regedit|terminal|command prompt|wscript|cscript|shell|bash|python|"
                    r"and|then|or|also|delete|run|execute|install|download)\b|\.exe\b", re.I)


def has_extra_action(text):
    """Keep other commands and private arguments out of the legacy greedy web search."""
    t = _PREFIX.sub("", text)
    return bool(_RESEARCH.match(t) and re.search(r"\b(?:google|web|online|internet)\b", t, re.I)
                and (_UNSUPPORTED.search(t) or _SPLIT.search(t)))


def research_topic(text):
    t = _PREFIX.sub("", " ".join(text.split())).strip(" .?!")
    m = _RESEARCH.match(t)
    if not m or _UNSUPPORTED.search(t) or not _DETAILS.search(t):
        return ""
    if not re.search(r"\b(?:google|online|web|internet|websites?|sources?|web pages?|sites?)\b", t, re.I):
        return ""
    # Conjunctions like "wind and solar" belong to the subject.
    topic = _TAIL.split(m[1], maxsplit=1)[0].strip(" ,.")
    topic = re.sub(r"^(?:on\s+)?" + _WEB + r"\s+(?:for\s+|about\s+)?", "", topic, flags=re.I)
    topic = re.sub(r"\s+(?:(?:on|in|using|from)\s+" + _WEB + r"|online)$", "", topic, flags=re.I)
    topic = re.sub(r"^(?:for\s+)?(?:the\s+)?(?:info(?:rmation)?|details|facts)\s+(?:about|on)\s+", "", topic, flags=re.I)
    if _SPLIT.search(topic) or re.search(r"\b(?:my files?|my screen|my documents?|in my)\b", topic, re.I):
        return ""
    return topic.strip(' "“”,.?')


def plan(text):
    """Recognize the whole request before dispatch."""
    from core.command_router import route
    pair=re.fullmatch(r"(open (?:google )?chrome with (?:my )?[\w .-]{1,40} profile) and (find my [\w .-]{1,60} notes)[.!?]?",text.strip(),re.I)
    if pair:
        steps=[route(x) for x in pair.groups()]
        if all(steps) and [s[0] for s in steps]==["open_app","search_files"]:
            return steps
    t = re.sub(r"^first[ ,]+", "", _PREFIX.sub("", text.strip()), flags=re.I)
    if len(t) > 1400 or _UNSUPPORTED.search(t) or not re.match(r"^" + _ACTION + r"\b", t, re.I):
        return []
    parts = []
    for part in _SPLIT.split(t):
        part = _PREFIX.sub("", part).strip(" ,.!?")
        if re.match(r"^(?:open|launch|start)\s", part, re.I):
            from core.app_memory import APPS
            names = re.split(r"\s*(?:,\s*(?:and\s+)?|\s+and\s+)", part.split(None, 1)[1], flags=re.I)
            known = {label.casefold() for label, _ in APPS.values()} | {"chrome", "edge", "word", "vs code"}
            if len(names) > 1 and all(n.casefold() in known for n in names):
                parts.extend("open " + n for n in names)
                continue
        parts.append(part)
    if not 1 <= len(parts) <= 8 or len(parts) > 1 and re.search(r'["“”\x60]', t):
        return []
    steps = []
    for part in parts:
        topic = research_topic(part)
        if topic and re.search(r"\b(?:my|private|local)\s+(?:documents?|clipboard|messages?|notes?|files?|screen|history)\b", topic, re.I):
            return []
        if not topic and len(parts) > 1 and re.fullmatch(r"research\s+.+", part, re.I):
            topic = part.split(None, 1)[1]
            if re.search(r"\b(?:my|private|local|documents?|files?|screen|clipboard)\b", topic, re.I):
                return []
        if topic:
            step = ("web_search", {"query": topic, "mode": "research"})
        elif len(parts) > 1:
            step = route(re.sub(r"^(?:check|show)(?: me)?(?: my| the)? (?:system|pc|laptop) (?:health|status)$",
                                "system status", part, flags=re.I))
            if not step or step[0] not in VOICE_TOOLS:
                return []
            if step[0] == "manage_schedule" and step[1].get("action") != "list":
                return []
            if step[0] == "open_app":
                app = step[1]["app_name"]
                if not _APP.fullmatch(app) or _SHELL.search(app):
                    return []
            if step[0] == "web_search":
                if step[1].get("mode"):
                    return []
                step = ("web_search", {**step[1], "mode": "research"})
        else:
            return []
        steps.append(step)
    return steps


def _prune(store):
    with store.db:
        store.db.execute("DELETE FROM tasks WHERE status='done' OR created < ?", (time.time() - 7 * 86400,))
        store.db.execute("DELETE FROM tasks WHERE id NOT IN (SELECT id FROM tasks ORDER BY id DESC LIMIT 12)")
        store.db.execute("DELETE FROM history WHERE task_id NOT IN (SELECT id FROM tasks)")


def pending():
    if not PATH.exists():
        return []
    with _lock, closing(TaskStore(PATH)) as store:
        _prune(store)
        return list(reversed(store.list()))


def _remember(topic):
    with _lock, closing(TaskStore(PATH)) as store:
        _prune(store)
        row = next((r for r in store.list() if r.title == topic), None) or store.add(topic)
        _prune(store)
        return row.id


def _finish(task_id):
    with _lock, closing(TaskStore(PATH)) as store:
        store.db.execute("PRAGMA secure_delete=ON")
        store.done(task_id)
        _prune(store)


def clear():
    with _lock, closing(TaskStore(PATH)) as store:
        store.db.execute("PRAGMA secure_delete=ON")
        with store.db:
            for table in ("notes", "history", "tasks"):
                store.db.execute(f"DELETE FROM {table}")


def control(text):
    command = text.strip(" .!?").casefold()
    if command == "clear pending research":
        clear()
        return "Cleared unfinished research topics."
    if command in {"pending research", "show pending research", "list pending research"}:
        return "\n".join(f"#{r.id} · {r.title}" for r in pending()) or "No pending research."
    if command in {"resume all pending research", "retry all pending research"}:
        rows = pending()
        return [("web_search", {"query": r.title, "mode": "research"}) for r in rows] or "No pending research."
    m = re.fullmatch(r"(?:resume|continue|retry)(?: my)?(?: last)? research(?: #?(\d+))?", command)
    if m:
        rows = [r for r in pending() if not m[1] or r.id == int(m[1])]
        if not rows:
            return "No matching unfinished research."
        if not m[1] and len(rows) > 1:
            return "Choose a topic with “resume research #number”.\n" + control("pending research")
        return [("web_search", {"query": rows[0].title, "mode": "research"})]


def _label(name, args):
    if name == "open_app":
        return "Open " + args["app_name"][:42]
    return {"web_search": "Research public sources", "system_status": "Check system health",
            "reminder": "Set reminder", "manage_schedule": "List reminders"}.get(name, name.replace("_", " "))


def execute(steps, run_tool, cancel, progress):
    """Use Freefall's task store with JARVIS permission checks and cancellation."""
    from core.presentation import task_event
    total = len(steps)
    for name, args in steps:
        if name == "web_search" and private(args["query"]):
            return "This could include private data. Please give only a public search topic."
    run_id = "queue-" + uuid4().hex
    state = {"status": "FAILED", "finished": 0, "verification": "Not completed"}
    goal = " → ".join(_label(name, args) for name, args in steps)
    task_event(run_id, goal=goal, total=total)
    try:
        return _execute(steps, run_tool, cancel, progress, run_id, state)
    finally:
        if cancel.is_set() and state["finished"] < total:
            state.update(status="CANCELLED", verification="Stopped before completion")
        task_event(run_id, **state)


def _execute(steps, run_tool, cancel, progress, run_id, state):
    from core.presentation import task_event
    total = len(steps)
    reports = []
    saved_topics = {}
    if not cancel.is_set() and not egress.blocks_cloud():
        for name, args in steps:
            if name == "web_search":
                saved_topics[args["query"]] = _remember(args["query"])
    with closing(TaskStore()) as store:
        tasks = [store.add(name) for name, args in steps]
        for i, (name, args) in enumerate(steps):
            if cancel.is_set():
                reports.append("Stopped on request.")
                break
            current = store.activate(tasks[i].id)
            label = _label(name, args)
            task_event(run_id, step=label, finished=i, verification="Pending")
            progress(f"{i + 1} of {total} · " + label)
            saved = None
            if name == "web_search":
                if egress.blocks_cloud():
                    state.update(status="PARTIAL" if i else "FAILED", verification="Local-only mode")
                    reports.append("Local-only mode is on. Online research is turned off.")
                    break
                saved = saved_topics.get(args["query"])
            if saved and offline.disconnected():
                output = "Not run: no internet connection."
            else:
                output = run_tool(name, args)
            result = ToolResult.from_output(name, output)
            reports.append(result.output)
            if cancel.is_set() or not result.ok:
                status = {Status.VERIFICATION_REQUIRED: "VERIFICATION_REQUIRED",
                          Status.TIMED_OUT: "VERIFICATION_REQUIRED", Status.CANCELLED: "CANCELLED",
                          Status.CONFIRMATION_REQUIRED: "PARTIAL"}.get(result.status)
                state.update(status=status or ("PARTIAL" if i else "FAILED"),
                             verification=result.status.value.replace("_", " ").capitalize())
                if saved:
                    reports.append(f"When ready, type “resume research #{saved}”.")
                elif saved_topics:
                    reports.append("Use “pending research” to see the remaining topics.")
                if result.status == Status.CONFIRMATION_REQUIRED:
                    reports.append("Review the confirmation. Later steps have not run.")
                break
            if saved:
                _finish(saved)
                saved_topics.pop(args["query"], None)
            store.done(current.id)
            state["finished"] = i + 1
        done = len(store.list("done"))
    if done == total:
        state.update(status="COMPLETED", verification="All steps reported success")
    if total > 1:
        reports.insert(0, f"**{done} of {total} tasks completed.**")
    return "\n\n".join(reports)
