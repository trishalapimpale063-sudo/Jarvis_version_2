"""Long tasks (core/long_task.py, 17 Dec 2026). Scripted models and fake tools: no network, keys or real actions."""
import json
import threading
from types import SimpleNamespace

import pytest

from core import long_task as lt

DECLS = [
    {"name": "open_app", "description": "Open an app", "parameters": {"type": "OBJECT", "properties": {"app_name": {"type": "STRING"}},
                                                                       "required": ["app_name"]}},
    {"name": "web_search", "description": "Search the web", "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}}}},
    {"name": "long_task", "description": "this tool itself", "parameters": {"type": "OBJECT", "properties": {}}},
]
PARTS = {"approach": "Search first, then write.", "parts": [
    {"id": 1, "kind": "do", "goal": "search the web for laptop reviews", "done_when": "results found", "needs": []},
    {"id": 2, "kind": "do", "goal": "open Notepad", "done_when": "Notepad is open", "needs": []},
    {"id": 3, "kind": "think", "goal": "write a short comparison from part 1", "done_when": "", "needs": [1]},
]}


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(lt, "STATE_FILE", tmp_path / "long_tasks.json")
    monkeypatch.setattr(lt, "PLAYBOOK_FILE", tmp_path / "long_task_playbook.json")
    monkeypatch.setattr(lt, "_profile", lambda: dict(lt.PROFILE, review="off"))
    lt._running.clear()
    return tmp_path


class Tools:
    """Fake planner + executor: each part becomes one step; `fail` lists part goals that fail `times` times."""

    def __init__(self, fail=(), times=1, confirm=()):
        self.fail, self.times, self.confirm, self.seen, self.contexts = set(fail), times, set(confirm), [], []

    def plan(self, text, decls, context, cancel):
        self.contexts.append(context)
        assert "long_task" not in {d["name"] for d in decls}            # never plans itself
        return SimpleNamespace(valid=True, clarify="", problem="", steps=[{"step_id": 1, "tool_name": "open_app",
                                                                            "parameters": {"app_name": text[:20]}}])

    def execute(self, steps, goal):
        self.seen.append(goal)
        if goal in self.confirm:
            return {"status": "CONFIRMATION_PENDING", "completed": False}, "Waiting for your OK"
        if goal in self.fail and self.seen.count(goal) <= self.times:
            return {"status": "FAILED", "completed": False}, f"Task Incomplete: {goal} broke"
        return {"status": "COMPLETED", "completed": True}, f"Task Succeeded: {goal} worked"


def think(task, part, cancel):
    return f"Comparison based on: {lt._context(task, part)}"


def scripted(*replies):
    replies = list(replies)
    return lambda prompt: (replies.pop(0), "openai")


def test_decompose_checks_the_parts_and_runs_them_in_order():
    task, problem = lt.decompose("compare laptops and write it up", DECLS, chat=scripted(json.dumps(PARTS)))
    assert problem == "" and [p.kind for p in task.parts] == ["do", "do", "think"] and task.approach
    tools = Tools()
    task = lt.run(task, DECLS[:2], plan=tools.plan, execute=tools.execute, think=think)
    assert task.state == "done" and [p.status for p in task.parts] == ["done"] * 3
    assert tools.seen == ["search the web for laptop reviews", "open Notepad"]
    assert "search the web for laptop reviews worked" in task.parts[2].result     # part 3 used part 1's result
    assert "open Notepad worked" not in task.parts[2].result                       # but only the part it needs
    text = lt.report(task)
    assert text.startswith("**Long task done** (3/3 parts)") and "**Result:**" in text


def test_a_failed_part_is_replanned_once_with_the_failure_in_view():
    task, _ = lt.decompose("g g g", DECLS, chat=scripted(json.dumps(PARTS)))
    tools = Tools(fail={"open Notepad"}, times=1)
    task = lt.run(task, DECLS[:2], plan=tools.plan, execute=tools.execute, think=think)
    assert task.state == "done" and task.parts[1].attempts == 2
    assert "THE LAST ATTEMPT AT THIS PART FAILED" in tools.contexts[-1]


def test_two_failures_stop_the_task_and_resume_continues_where_it_stopped():
    task, _ = lt.decompose("g g g", DECLS, chat=scripted(json.dumps(PARTS)))
    tools = Tools(fail={"open Notepad"}, times=2)
    task = lt.run(task, DECLS[:2], plan=tools.plan, execute=tools.execute, think=think)
    assert task.state == "failed" and [p.status for p in task.parts] == ["done", "failed", "pending"]
    assert "resume long task" in lt.report(task)
    saved = lt.latest()
    assert saved.id == task.id and saved.state == "failed"
    saved.parts[1].status = "pending"                                   # what resume does with a failed part
    tools2 = Tools()
    again = lt.run(saved, DECLS[:2], plan=tools2.plan, execute=tools2.execute, think=think)
    assert again.state == "done" and tools2.seen == ["open Notepad"]   # part 1 is not repeated


def test_a_confirmation_pauses_the_task():
    task, _ = lt.decompose("g g g", DECLS, chat=scripted(json.dumps(PARTS)))
    tools = Tools(confirm={"open Notepad"})
    task = lt.run(task, DECLS[:2], plan=tools.plan, execute=tools.execute, think=think)
    assert task.state == "waiting" and task.parts[1].status == "confirm" and task.parts[2].status == "pending"


def test_stop_ends_between_parts():
    task, _ = lt.decompose("g g g", DECLS, chat=scripted(json.dumps(PARTS)))
    cancel = threading.Event()
    tools = Tools()
    original = tools.execute
    tools.execute = lambda steps, goal: (cancel.set(), original(steps, goal))[1]
    task = lt.run(task, DECLS[:2], cancel=cancel, plan=tools.plan, execute=tools.execute, think=think)
    assert task.state == "stopped" and tools.seen == ["search the web for laptop reviews"]


def test_a_part_with_no_usable_plan_is_done_by_the_model():
    task, _ = lt.decompose("g g g", DECLS, chat=scripted(json.dumps(PARTS)))
    no_plan = lambda *a: SimpleNamespace(valid=False, clarify="", problem="nothing to do", steps=[])   # noqa: E731
    task = lt.run(task, DECLS[:2], plan=no_plan, execute=Tools().execute, think=lambda t, p, c: "thought it through")
    assert task.state == "done" and all(p.result == "thought it through" for p in task.parts)


@pytest.mark.parametrize("raw, problem", [
    ("not json", "no readable"), (json.dumps({"parts": []}), "empty"),
    (json.dumps({"parts": [{"id": 1}]}), "no goal"),
    (json.dumps({"parts": [{"goal": f"p{i}"} for i in range(20)]}), "more than"),
])
def test_bad_breakdowns_are_refused(raw, problem):
    task, why = lt.decompose("goal here please", DECLS, chat=scripted(raw))
    assert task is None and problem in why


def test_a_clarifying_question_comes_back_to_the_owner():
    task, why = lt.decompose("send it to him", DECLS, chat=scripted(json.dumps({"clarify": "Who should get it?"})))
    assert task is None and why == "Who should get it?"


def test_needs_cannot_point_forward_or_at_themselves():
    parts, problem = lt.check_parts({"parts": [{"goal": "a", "needs": [2, 1]}, {"goal": "b", "needs": [1, 2, 9]}]})
    assert problem == "" and parts[0].needs == [] and parts[1].needs == [1]


def test_review_by_a_second_model_can_improve_the_plan(monkeypatch):
    task, _ = lt.decompose("g g g", DECLS, chat=scripted(json.dumps(PARTS)))
    better = {"ok": False, "why": "Notepad first is faster", "approach": "Open Notepad first.",
              "parts": [PARTS["parts"][1], PARTS["parts"][0], PARTS["parts"][2]]}
    task = lt.review(task, DECLS, chat=scripted(json.dumps(better)), profile=dict(lt.PROFILE, review="on"))
    assert task.parts[0].goal == "open Notepad" and task.reviewed_by == "openai"
    assert any("Notepad first is faster" in n for n in task.notes)
    same = lt.review(task, DECLS, chat=scripted(json.dumps({"ok": True})), profile=dict(lt.PROFILE, review="on"))
    assert same.parts[0].goal == "open Notepad"
    kept = lt.review(task, DECLS, chat=scripted("rubbish"), profile=dict(lt.PROFILE, review="on"))
    assert kept.parts[0].goal == "open Notepad"


def test_review_uses_a_different_provider(monkeypatch):
    from core import llm_router
    monkeypatch.setattr(llm_router, "provider_order", lambda hard=False, need_vision=False, prefer=None: ["openai", "kimi"])
    asked = []
    monkeypatch.setattr(lt, "_chat", lambda prompt, profile, cancel, only="": asked.append(only) or ('{"ok": true}', only))
    task, _ = lt.decompose("g g g", DECLS, chat=scripted(json.dumps(PARTS)))
    lt.review(task, DECLS, profile=dict(lt.PROFILE, review="auto"))
    assert asked == ["kimi"]                                           # not the planner (openai)


def test_finished_tasks_become_examples_for_similar_goals():
    task, _ = lt.decompose("compare gaming laptops under 1000 dollars", DECLS, chat=scripted(json.dumps(PARTS)))
    tools = Tools()
    lt.run(task, DECLS[:2], plan=tools.plan, execute=tools.execute, think=think)
    example = lt.similar("compare the best gaming laptops under 1200 dollars")
    assert "search the web for laptop reviews" in example and "worked" not in example   # parts, never results
    assert lt.similar("water the plants") == ""


@pytest.mark.parametrize("typed, want", [
    ("long task: research the top 3 laptops and write a comparison in Notepad", ("start", "research the top 3 laptops and write a comparison in Notepad")),
    ("#longtask organise my downloads folder by file type", ("start", "organise my downloads folder by file type")),
    ("This is a long term task: plan my week and set reminders", ("start", "plan my week and set reminders")),
    ("Jarvis, break this into small steps and do them one by one: clean my desktop and back up my photos",
     ("start", "clean my desktop and back up my photos")),
    ("Find three recipes, make a shopping list and save it on the desktop, break it into steps",
     ("start", "Find three recipes, make a shopping list and save it on the desktop")),
    ("resume long task", ("resume", "")), ("long task status", ("status", "")), ("cancel the long task", ("cancel", "")),
])
def test_triggers(typed, want):
    assert lt.match(typed) == want


@pytest.mark.parametrize("typed", ["what is a long task", "long task: hi", "open notepad", "break it", "the task is long"])
def test_not_a_long_task(typed):
    assert lt.match(typed) is None


def test_handle_end_to_end_with_fakes(monkeypatch):
    monkeypatch.setattr(lt, "_chat", lambda prompt, profile, cancel, only="": (json.dumps(PARTS), "openai"))
    tools = Tools()
    monkeypatch.setattr(lt, "_default_plan", tools.plan)
    monkeypatch.setattr(lt, "_default_execute", tools.execute)
    monkeypatch.setattr(lt, "_default_think", think)
    said = []
    text = lt.handle("start", "compare laptops and write it up", DECLS, progress=said.append)
    assert text.startswith("**Long task done**") and said[0] == "Breaking the task into small parts…"
    assert any(s.startswith("Long task · part 3/3") for s in said)
    assert lt.handle("status", "", []).startswith("**Long task done**")
    assert lt.handle("resume", "", DECLS) == "There is no unfinished long task to resume."
    assert lt.handle("cancel", "", []) == "There is no unfinished long task."


def test_only_one_long_task_at_a_time():
    lt._running.set()
    try:
        assert "already running" in lt.handle("start", "a b c d", DECLS)
    finally:
        lt._running.clear()


def test_voice_tool_starts_in_the_background(monkeypatch):
    from actions import long_task as tool
    done = threading.Event()
    got = {}
    monkeypatch.setattr(lt, "handle", lambda action, goal, decls, cancel=None, progress=None: (progress("p"), "**Long task done** x")[1])

    class Player:
        def write_log(self, text):
            got.setdefault("log", []).append(text)

        def ui_event(self, ev):
            got["chat"] = ev["text"]

    def speak(text):
        got["spoken"] = text
        done.set()
    reply = tool.long_task({"goal": "organise my files and photos"}, player=Player(), speak=speak)
    assert reply.startswith("Working on it") and done.wait(5)
    assert got["chat"] == "**Long task done** x" and got["log"] == ["SYS: p"] and "finished" in got["spoken"]
    assert "Tell me the whole goal" in tool.long_task({"goal": "hi"})
