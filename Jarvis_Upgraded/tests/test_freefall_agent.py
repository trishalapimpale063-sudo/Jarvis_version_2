"""Freefall mode (core/freefall_agent.py): the real Freefall agent drives the desktop. A scripted Freefall process stands
in here: nothing is captured, clicked or typed, and no key leaves the test."""
import io
import threading
import time
from types import SimpleNamespace

import pytest

from core import freefall_agent as ff
from core.command_router import route


@pytest.fixture
def agent(monkeypatch, tmp_path):
    monkeypatch.setattr(ff, "problem", lambda: "")
    monkeypatch.setattr(ff, "model_and_keys", lambda: ("gemini:gemini-3.1-flash-lite", {"GEMINI_API_KEY": "AIzaSECRET"}))
    monkeypatch.setattr(ff, "RUNS", tmp_path / "runs")
    a = ff.Agent()
    a.log = lambda text: None
    yield a
    if a.active:
        a.stop()


@pytest.mark.parametrize("said, action", [
    ("hey just initialize my free fall", "start"), ("Jarvis, initialise my freefall.", "start"),
    ("start free fall", "start"), ("please turn on free fall mode", "start"), ("stop free fall", "stop"),
    ("exit freefall mode", "stop"), ("free fall status", "status"), ("what is freefall doing", "status"),
    ("cancel this task", "cancel"),
])
def test_control_phrases(said, action):
    assert ff.command(said) == (action, "")


@pytest.mark.parametrize("said", ["open notepad", "free fall is a movie", "start a free fall", "what is freefall"])
def test_not_control_phrases(said):
    assert ff.command(said) is None


def test_router_starts_and_stops_but_cancel_only_while_on(monkeypatch):
    assert route("hey just initialize my free fall") == ("freefall", {"action": "start"})
    assert route("stop free fall") == ("freefall", {"action": "stop"})
    monkeypatch.setattr(ff.AGENT, "active", False)
    assert route("cancel this task") is None or route("cancel this task")[0] != "freefall"
    monkeypatch.setattr(ff.AGENT, "active", True)
    assert route("cancel this task") == ("freefall", {"action": "cancel"})


def test_start_needs_the_install_and_a_key(monkeypatch):
    a = ff.Agent()
    monkeypatch.setattr(ff, "problem", lambda: "The Freefall repo is missing.")
    assert a.start() == "The Freefall repo is missing." and not a.active
    monkeypatch.setattr(ff, "problem", lambda: "")
    monkeypatch.setattr(ff, "model_and_keys", lambda: ("", {}))
    assert "needs a Gemini, OpenAI or Claude key" in a.start() and not a.active


def test_tasks_run_one_after_another_and_repeats_are_dropped(agent, monkeypatch):
    ran, gate = [], threading.Event()

    def fake_run(task, popen=None):
        ran.append(task)
        gate.wait(2)
        return {"ok": True, "summary": f"{task} done"}
    monkeypatch.setattr(agent, "run_task", fake_run)
    notices = []
    agent.notice = notices.append
    assert agent.start().startswith("Freefall is on") and agent.active
    assert agent.start() == "Freefall is already on. Say what to do on the computer."
    assert agent.submit("open Chrome and search the weather, then open Notepad").startswith("Freefall is on it")
    assert agent.submit("open Chrome and search the weather, then open Notepad") == "Freefall already has that task."
    time.sleep(0.2)
    assert "task 2" in agent.submit("open calculator")
    assert "Working on: open Chrome" in agent.status() and "Waiting: 1" in agent.status()
    gate.set()
    for _ in range(50):
        if len(notices) == 2:
            break
        time.sleep(0.05)
    assert ran == ["open Chrome and search the weather, then open Notepad", "open calculator"]
    assert notices == ["✓ Freefall: open Chrome and search the weather, then open Notepad done",
                       "✓ Freefall: open calculator done"]
    assert agent.stop() == "Freefall is off." and not agent.active
    assert agent.submit("anything") == "Freefall is off. Say initialize my free fall first."


class Proc:
    """A scripted `freefall run`: prints like the real CLI and waits for the [y/N] answer."""

    def __init__(self, args, lines, prompt=None, code=0):
        self.args, self.code = args, code
        self.answer = io.BytesIO()
        out = "".join(line + "\n" for line in lines[:2])
        if prompt:
            out += prompt
        self._tail = "".join(line + "\n" for line in lines[2:])
        self.stdout = Pipe(out.encode(), self)
        self.stdin = self.answer
        self.terminated = False

    def poll(self):
        return None

    def wait(self, timeout=None):
        return self.code

    def terminate(self):
        self.terminated = True


class Pipe:
    def __init__(self, first, proc):
        self.parts, self.proc = [first], proc

    def read1(self, n):
        if self.parts:
            return self.parts.pop(0)
        tail, self.proc._tail = self.proc._tail, ""
        return tail.encode()


def test_a_run_reports_steps_asks_through_jarvis_and_keeps_the_key_out_of_the_command(agent):
    made, asked = {}, []
    lines = ["[  0.001] freefall 0.3.0 | mode=live", "[  4.612] cmd 1.1  click \"Send\"",
             "[  9.000] cmd 1.2  done \"Sent the message\"", "[  9.100] result: done after 2 turn(s), 2 command(s): Sent it"]

    def popen(args, **kw):
        made.update(args=args, env=kw["env"])
        made["proc"] = Proc(args, lines, prompt="\n[confirm] click Send  (sends a message). Run it? [y/N] ")
        return made["proc"]
    agent.confirm = lambda what: asked.append(what) or True
    logged = []
    agent.log = logged.append
    out = agent.run_task("send hi to Sam on WhatsApp", popen=popen)
    assert out["ok"] and out["summary"].startswith("Sent it (1 action(s)")
    assert asked == ["click Send (sends a message)."]
    assert made["proc"].answer.getvalue() == b"y\n"
    assert made["args"][:4] == [str(ff.EXE), "run", "--live", "--yes-live"]
    assert "AIzaSECRET" not in " ".join(made["args"]) and made["env"]["GEMINI_API_KEY"] == "AIzaSECRET"
    assert any("click \"Send\"" in line for line in logged)


def test_a_no_answer_and_a_failed_run(agent):
    lines = ["[  0.001] freefall 0.3.0", "[  1.000] cmd 1.1  type \"hello\"",
             "[  2.000] result: stopped after 1 turn(s): the user pressed Esc twice"]
    holder = {}

    def popen(args, **kw):
        holder["p"] = Proc(args, lines, prompt="\n[confirm] delete file  (deletes). Run it? [y/N] ", code=1)
        return holder["p"]
    agent.confirm = lambda what: False
    out = agent.run_task("delete my notes", popen=popen)
    assert not out["ok"] and "the user pressed Esc twice" in out["summary"]
    assert holder["p"].answer.getvalue() == b"n\n"


def test_desktop_tools_step_aside_while_freefall_is_on(agent, monkeypatch):
    from core.safety import turn
    submitted = []
    monkeypatch.setattr(agent, "submit", lambda text, source="voice": submitted.append(text) or f"Freefall is on it: {text}")
    turn.note_user("open notepad and write a shopping list", source="voice")
    assert agent.reroute("open_app") is None                         # Freefall is off: JARVIS's tools work as usual
    agent.active = True
    assert agent.reroute("web_search") is None                       # not a desktop tool
    assert agent.reroute("ui_task") == "Freefall is on it: open notepad and write a shopping list"
    turn.note_user("stop free fall", source="voice")
    assert agent.reroute("ui_task") is None                          # a control phrase is never a task
    agent.active = False


def test_the_runtime_hands_desktop_tools_to_freefall(monkeypatch):
    from core import tool_runtime
    from core.safety import turn
    monkeypatch.setattr(ff.AGENT, "active", True)
    monkeypatch.setattr(ff.AGENT, "submit", lambda text, source="voice": f"Freefall is on it: {text}")
    turn.note_user("open calculator", source="chat")
    ran = []
    res = tool_runtime.invoke("open_app", {"app_name": "calculator"}, lambda p: ran.append(p) or "opened",
                              {"name": "open_app", "parameters": {"type": "OBJECT", "properties": {"app_name": {"type": "STRING"}}}})
    assert ran == [] and "Freefall is on it: open calculator" in res.as_text()


def test_freefall_replies_carry_their_own_outcome_through_the_runtime(agent, monkeypatch):
    """2026-12-18 07:01: "Freefall is on. Tell me what to do…" was read as a failure ("tell me"), so the voice model
    retried, then went back to its own tools. Replies now say their outcome; the task text is never re-read."""
    from core import tool_runtime
    from core.safety import turn
    from core.tool_result import Status
    monkeypatch.setattr(ff, "AGENT", agent)
    monkeypatch.setattr(agent, "_loop", lambda: None)
    decl = {"name": "freefall", "parameters": {"type": "OBJECT", "properties": {"action": {"type": "STRING"}}}}
    from actions.freefall_control import freefall

    def run(action):
        return tool_runtime.invoke("freefall", {"action": action}, lambda p: freefall(p), decl)
    turn.note_user("hey just initialize my free fall", source="voice")
    first, again = run("start"), run("start")
    assert first.status == Status.SUCCESS and first.output.startswith("Freefall is on") and agent.active
    assert again.status == Status.SUCCESS and "already on" in again.output
    assert run("status").status == Status.SUCCESS and run("cancel").status == Status.SUCCESS
    turn.note_user("tell me why the upload could not finish and fix it", source="voice")   # failure words, but a task
    handed = tool_runtime.invoke("ui_task", {"goal": "x"}, lambda p: pytest.fail("JARVIS must not act"),
                                 {"name": "ui_task", "parameters": {"type": "OBJECT", "properties": {"goal": {"type": "STRING"}}}})
    assert handed.status == Status.SUCCESS and handed.output.startswith("Freefall is on it: tell me why")
    assert run("stop").status == Status.SUCCESS and not agent.active
    assert ff.result("freefall", agent.submit("open paint")).status == Status.FAILED          # off: not taken
    assert ff.result("freefall", agent.submit("  ")).status == Status.NEEDS_INPUT
    monkeypatch.setattr(ff, "problem", lambda: "Freefall is not installed in freefall_env.")
    assert run("start").status == Status.FAILED and not agent.active


def test_the_tool(monkeypatch):
    from actions.freefall_control import freefall
    from core.safety import turn
    calls = []
    fake = SimpleNamespace(start=lambda: "on", stop=lambda: "off", status=lambda: "status", cancel_current=lambda: "cancelled",
                           submit=lambda text, source="voice": calls.append(text) or "queued")
    monkeypatch.setattr(ff, "AGENT", fake)
    assert [freefall({"action": a}) for a in ("start", "stop", "status", "cancel")] == ["on", "off", "status", "cancelled"]
    turn.note_user("Jarvis open paint and draw a circle", source="voice")
    assert freefall({"action": "task", "task": "draw circle"}) == "queued"
    assert calls == ["Jarvis open paint and draw a circle"]           # the owner's own words, not the model's paraphrase


def test_freefall_is_installed_unmodified_in_the_project():
    if ff.problem():
        pytest.skip(ff.problem())
    assert (ff.REPO / "pyproject.toml").read_text(encoding="utf-8").count('name = "freefall"') == 1
