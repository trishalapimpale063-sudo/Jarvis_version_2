"""Routines (scheduled requests), the OpenAI-compatible API server and model-call traces — ported from OpenJarvis's
scheduler, server and traces. Time is simulated; the API server binds to a random port on 127.0.0.1; no network."""
import json
import urllib.error
import urllib.request
from datetime import datetime

import pytest

from actions.routines import routines_action
from core import llm_router as R, routines, tool_runtime, traces
from core.api_server import ApiServer
from core.routines import Routines
from core.routines.schedule import BadSchedule, parse


# ── schedules ───────────────────────────────────────────────────────────────
THU = datetime(2026, 12, 10, 18, 30)


@pytest.mark.parametrize("text,kind,nxt", [
    ("every weekday at 8am", "cron", datetime(2026, 12, 11, 8, 0)),
    ("daily 21:00", "cron", datetime(2026, 12, 10, 21, 0)),
    ("every monday at 9", "cron", datetime(2026, 12, 14, 9, 0)),
    ("mondays and thursdays at 18:00", "cron", datetime(2026, 12, 14, 18, 0)),
    ("weekends at 10", "cron", datetime(2026, 12, 12, 10, 0)),
    ("every 2 hours", "interval", datetime(2026, 12, 10, 20, 30)),
    ("tomorrow at 9", "once", datetime(2026, 12, 11, 9, 0)),
    ("0 8 1 * *", "cron", datetime(2027, 1, 1, 8, 0)),
])
def test_schedules(text, kind, nxt):
    spec = parse(text, THU)
    assert spec.kind == kind and spec.next_after(THU) == nxt


@pytest.mark.parametrize("bad", ["every minute", "whenever", "yesterday at 9", "daily at 25:00", "61 * * * *"])
def test_bad_schedules_are_refused(bad):
    with pytest.raises(BadSchedule):
        parse(bad, THU)


# ── running routines ────────────────────────────────────────────────────────
class Clock:
    def __init__(self, dt):
        self.now = dt.timestamp()

    def __call__(self):
        return self.now


@pytest.fixture
def reg(tmp_path):
    asked = []
    clock = Clock(THU)
    r = Routines(tmp_path / "routines.db", runner=lambda prompt: asked.append(prompt) or f"done: {prompt}", clock=clock)
    yield r, asked, clock
    r.stop()


def test_a_routine_runs_when_due_and_reschedules(reg):
    r, asked, clock = reg
    item = r.add("summarise my unread email", "every weekday at 8am", "morning email")
    assert r.tick() == 0 and asked == []
    clock.now = datetime(2026, 12, 11, 8, 0, 30).timestamp()
    assert r.tick() == 1 and asked == ["summarise my unread email"]
    again = r.find(item.id)
    assert datetime.fromtimestamp(again.next_run) == datetime(2026, 12, 14, 8, 0)      # Friday -> Monday
    assert r.history(item.id)[0][2] == 1


def test_missed_runs_run_once_not_many_times(reg):
    r, asked, clock = reg
    r.add("check the news", "every 2 hours")
    clock.now = datetime(2026, 12, 12, 9, 0).timestamp()                                 # PC was off for 38 hours
    assert r.tick() == 1 and r.tick() == 0 and len(asked) == 1


def test_one_time_routine_completes(reg):
    r, asked, clock = reg
    item = r.add("remind me what is due this week", "tomorrow at 9")
    clock.now = datetime(2026, 12, 11, 9, 1).timestamp()
    r.tick()
    assert r.find(item.id).status == "completed" and r.tick() == 0


def test_paused_routines_do_not_run_and_failures_are_recorded(tmp_path):
    clock = Clock(THU)

    def boom(prompt):
        raise RuntimeError("no internet")
    r = Routines(tmp_path / "r.db", runner=boom, clock=clock)
    a = r.add("weather report", "daily 19:00", "weather")
    b = r.add("news digest", "daily 19:00", "news")
    r.set_status(b.id, "paused")
    clock.now = datetime(2026, 12, 10, 19, 0, 5).timestamp()
    assert r.tick() == 1
    assert r.history(a.id)[0][2] == 0 and "no internet" in r.history(a.id)[0][3] and r.history(b.id) == []


def test_a_run_counts_as_the_users_own_words(reg):
    from core.safety import turn
    r, asked, clock = reg
    item = r.add("delete old files in my downloads folder", "daily 19:00")
    r.run(r.find(item.id))
    assert turn.current().source == "routine" and "downloads" in turn.current().text


def test_routines_tool(tmp_path, monkeypatch):
    monkeypatch.setattr(routines, "_instance", Routines(tmp_path / "t.db", runner=lambda p: "ok"))
    made = tool_runtime.invoke("routines", {"action": "create", "request": "summarise my calendar",
                                            "schedule": "every weekday at 7:30", "name": "calendar"}, routines_action)
    assert made.ok and "every weekday at 07:30" in made.output
    assert "calendar" in tool_runtime.invoke("routines", {"action": "list"}, routines_action).output
    assert "Paused" in routines_action({"action": "pause", "which": "calendar"})
    assert "Ran 'calendar' now (ok)" in routines_action({"action": "run_now", "which": "calendar"})
    assert "Cancelled" in routines_action({"action": "cancel", "which": "calendar"})
    assert "Not created" in routines_action({"action": "create", "request": "x", "schedule": "every minute"})


# ── traces ──────────────────────────────────────────────────────────────────
def test_every_model_call_is_traced_without_its_text(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_TRACES_FILE", str(tmp_path / "traces.jsonl"))
    monkeypatch.setattr(R, "provider_order", lambda *a, **k: ["openai"])
    monkeypatch.setattr(R, "pick_models", lambda *a, **k: ["gpt-test"])
    monkeypatch.setattr(R, "_sticky", {})
    calls = iter([R.LLMResult(text="secret answer", provider="openai", model="gpt-test"), R.LLMError("busy", "quota", 429, "openai")])

    def fake(*a, **k):
        v = next(calls)
        if isinstance(v, Exception):
            raise v
        return v
    monkeypatch.setattr(R, "_call", fake)
    from core import egress
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    R.chat([{"role": "user", "content": "my private question"}], task="chat")
    with pytest.raises(R.LLMError):
        R.chat([{"role": "user", "content": "again"}], task="chat")
    rows = traces.read(1)
    raw = (tmp_path / "traces.jsonl").read_text()
    assert len(rows) == 2 and rows[0]["ok"] and rows[0]["provider"] == "openai" and not rows[1]["ok"]
    assert "private question" not in raw and "secret answer" not in raw
    assert "openai / gpt-test: 1 calls" in traces.report(1)


# ── the API server ──────────────────────────────────────────────────────────
@pytest.fixture
def api():
    seen = []

    def fake_chat(messages, tier="fast", stream_cb=None, task=None, **k):
        seen.append((messages, tier))
        if stream_cb:
            for piece in ("Hello ", "from ", "JARVIS"):
                stream_cb(piece)
        return R.LLMResult(text="Hello from JARVIS", provider="local", model="qwen2.5:7b")
    srv = ApiServer(port=0, tok="jv-test-token", chat_fn=fake_chat).start()
    yield srv, seen
    srv.stop()


def _req(srv, path, body=None, token="jv-test-token", host=None):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.port}{path}", data=json.dumps(body).encode() if body else None,
                                 method="POST" if body else "GET")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    if host:
        req.add_header("Host", host)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_api_needs_the_token(api):
    srv, seen = api
    assert _req(srv, "/v1/models", token=None)[0] == 401
    assert _req(srv, "/v1/models", token="wrong")[0] == 401
    status, body = _req(srv, "/v1/models")
    assert status == 200 and {"jarvis", "jarvis-smart"} <= {m["id"] for m in json.loads(body)["data"]}


def test_api_refuses_other_hosts(api):
    srv, seen = api
    assert _req(srv, "/v1/models", host="evil.example:80")[0] == 403


def test_api_chat_and_tools_are_ignored(api):
    srv, seen = api
    status, body = _req(srv, "/v1/chat/completions", {"model": "jarvis-smart", "messages": [
        {"role": "system", "content": "be brief"}, {"role": "tool", "content": "x"},
        {"role": "user", "content": [{"type": "text", "text": "hi"}]}], "tools": [{"type": "function"}]})
    out = json.loads(body)
    assert status == 200 and out["choices"][0]["message"]["content"] == "Hello from JARVIS"
    messages, tier = seen[-1]
    assert tier == "smart" and [m["role"] for m in messages] == ["system", "user"] and messages[-1]["content"] == "hi"


def test_api_streams(api):
    srv, seen = api
    status, body = _req(srv, "/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}], "stream": True})
    pieces = [json.loads(line[6:])["choices"][0]["delta"].get("content", "")
              for line in body.splitlines() if line.startswith("data: {")]
    assert status == 200 and "".join(pieces) == "Hello from JARVIS" and body.rstrip().endswith("data: [DONE]")


def test_api_is_off_by_default(monkeypatch):
    from core import api_server
    monkeypatch.setattr(api_server, "_pref", lambda k, d=None: d)
    assert api_server.start_if_enabled() is None
