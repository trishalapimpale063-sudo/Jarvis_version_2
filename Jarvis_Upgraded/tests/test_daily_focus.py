"""Desktop day view, multi-step progress and conversation boundaries. All data is synthetic."""
from types import SimpleNamespace as Obj
from threading import Event
from unittest.mock import Mock
import time

import pytest

from core import app_memory, brain, egress, languages, offline, presentation, work_queue
from ultimate import notebook, world


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(app_memory, "memory", app_memory.AppMemory(tmp_path / "apps.db"))
    monkeypatch.setattr(notebook, "PATH", tmp_path / "notes.db")
    monkeypatch.setattr(work_queue, "PATH", tmp_path / "research.db")
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    monkeypatch.setattr(offline, "disconnected", lambda: False)
    monkeypatch.setattr(presentation, "_tasks", presentation.OrderedDict())
    return notebook.Notebook()


def test_local_only_priorities_and_stale_cards(local):
    local.save(kind="Note", title="private", body="never include this")
    local.save(kind="To-do", title="finished", done=True)
    local.save(kind="Reminder", title="Review the slides", due=time.time() - 120)
    local.save(kind="To-do", title="Prepare demo")
    topic = work_queue._remember("solar energy")
    picks, unavailable = world.picks()
    assert not unavailable
    assert [p.title for p in picks] == ["Review the slides", "Prepare demo", "solar energy"]
    assert picks[0].reason.startswith("Overdue")
    assert local.due() == ["Review the slides"]
    assert world.command_for(picks[2]) == f"resume research #{topic}"
    work_queue.clear()
    assert not world.command_for(picks[2])


def test_app_suggestions_require_permission_and_repeated_switches(local):
    m = app_memory.memory
    m.enable(True)
    for _ in range(2):
        m.observe("notepad.exe", 10)
        m.observe("calc.exe", 5)
    pick = world.picks()[0][0]
    assert pick.target == ("Notepad", "Calculator")
    assert world.command_for(pick) == "Open Notepad then open Calculator"
    m.enable(False)
    assert not world.picks()[0] and not world.command_for(pick)


@pytest.mark.parametrize("source,question", [("chat", "Brief me"), ("chat", "What should I focus on today?"),
                                            ("offline_voice", "मेरा दिन दिखाओ"), ("offline_voice", "ನನ್ನ ದಿನ ತೋರಿಸು")])
def test_brief_does_not_send_titles_to_models_or_chat(local, monkeypatch, source, question):
    local.save(kind="To-do", title="private task")
    prefs = Obj(world_dashboard=True, style="")
    ui = Obj(_win=Obj(_ultimate=Obj(prefs=prefs)), ui_event=Mock())
    b = brain.Brain(ui=ui, bus=Mock(), name_fn=lambda: "Jarvis")
    monkeypatch.setattr(b, "_run_llm", lambda *a, **k: pytest.fail("no model expected"))
    reply = b.handle(question, source=source, speak=False)
    assert "Your World" in reply and "private" not in reply
    ui.ui_event.assert_any_call({"type": "open_world"})
    prefs.world_dashboard = False
    ui.ui_event.reset_mock()
    assert "switched off" in b.handle(question, source=source, speak=False)
    assert all(c.args[0]["type"] != "open_world" for c in ui.ui_event.call_args_list)
    assert not world.requested("search for a product called brief me")


def test_dashboard_refresh_and_off_switch(local, monkeypatch):
    from PyQt6.QtWidgets import QApplication
    from ultimate.productivity import World
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(world, "specialists_verified", lambda: (2, 2))
    monkeypatch.setattr(world, "scheduled", lambda: [])
    monkeypatch.setattr(world, "pc_status", lambda: "ok")
    seen = []
    w = World(None, activate=seen.append)
    def refresh():
        w.refresh()
        end = time.monotonic() + 4
        while time.monotonic() < end and "checking" in w.section["pc"].text():
            app.processEvents()
            time.sleep(.01)
    refresh()
    assert not w.picks
    item = local.save(kind="To-do", title="Check the demo")
    refresh()
    assert w.picks[0].target == item
    assert "Check the demo" in w.pick_rows[0][1].text()
    w.pick_rows[0][2].click()
    assert seen == [w.picks[0]]
    token = w.generation
    w.refresh(False)
    w._on_loaded(token, {"picks": seen})
    assert not w.picks and not w.pick_rows[0][1].text()
    w.close()
    app.processEvents()


def test_status_and_safe_multi_step_research(local):
    plan = work_queue.plan("First, open Notepad, then check system status, finally research comets")
    assert [k for k, _ in plan] == ["open_app", "system_status", "web_search"]
    snapshots = []
    def run(tool, args):
        snapshots.append(presentation.task_snapshot()[0])
        return "Success"
    answer = work_queue.execute(plan, run, Event(), lambda msg: None)
    assert "3 of 3" in answer
    assert [s.finished for s in snapshots] == [0, 1, 2]
    assert presentation.task_snapshot()[0].status == "COMPLETED"
    assert "comets" not in presentation.current_task_progress()
    assert not work_queue.pending()
    assert not work_queue.plan("open Notepad then research my private documents")
    assert not work_queue.plan("Open Calculator, then email the file")


def test_stop_at_failure_resume_only_research(local, monkeypatch):
    plan = work_queue.plan("Google comets then Google sunlight then open Calculator")
    monkeypatch.setattr(offline, "disconnected", lambda: True)
    run = Mock(return_value="Success")
    work_queue.execute(plan, run, Event(), lambda _: None)
    run.assert_not_called()
    assert presentation.task_snapshot()[0].status == "FAILED"
    pending = work_queue.control("resume all pending research")
    assert [t for t, a in pending] == ["web_search", "web_search"]
    monkeypatch.setattr(offline, "disconnected", lambda: False)
    work_queue.execute(pending, run, Event(), lambda _: None)
    assert not work_queue.pending()
    stop = Event()
    stop.set()
    work_queue.execute(plan, run, stop, lambda _: None)
    assert presentation.task_snapshot()[0].status == "CANCELLED"
    assert not work_queue.pending()


def test_tool_exception_never_leaves_progress_running(local):
    with pytest.raises(RuntimeError):
        work_queue.execute(work_queue.plan("open Calculator and Notepad"), Mock(side_effect=RuntimeError),
                           Event(), lambda _: None)
    assert presentation.task_snapshot()[0].status == "FAILED"


@pytest.mark.parametrize("text,expected", [
    ("What is Hindi?", "English"), ("What is gravity? Explain in Hindi", "Hindi"),
    ("हिंदी में बताओ", "Hindi"), ("ನಮಸ್ಕಾರ", "Kannada"), ("speak Kannada", "Kannada"),
    ("कृपया reply in English", "English"), ("Sprechen Sie Deutsch?", "English"),
    ("Reply in French", "English"), ("தமிழ்", "English"), ("ನಮಸ್ಕಾರ हिंदी", "English"),
])
def test_language_choice(text, expected):
    assert languages.language(text) == expected


@pytest.mark.parametrize("text", ["Hola, ¿cómo estás?", "Bonjour, comment allez-vous ?", "Привет", "你好",
                                  "こんにちは", "நன்றி", "नमस्कार तुम्ही कसे आहात"])
def test_disallowed_output_not_streamed_or_spoken(text):
    events = []
    sink = brain._Sink(Obj(ui_event=events.append), "chat")
    sink.chunk(text[:3])
    sink.chunk(text[3:] + "\n")
    assert all(e["type"] != "chunk" for e in events)
    assert languages.answer_pair(text, "something else") == (languages.FALLBACK, languages.FALLBACK)
    assert languages.answer_pair("Hello", text) == ("Hello", "")
    sink.chunk(brain.router.RESET)
    sink.chunk("Hello there.\n")
    assert events[-1]["type"] == "chunk"


def test_allowed_output_and_code():
    for text in ("Hello, how are you?", "ನಮಸ್ಕಾರ ನೀವು ಹೇಗಿದ್ದೀರಿ?", "नमस्ते आप कैसे हैं?",
                 "ΑΒ = 3π", "Use \x60print('你好')\x60 to display the sample."):
        assert languages.checked(text) == text
    from memory.memory_manager import format_memory_for_prompt
    assert "Spanish" not in format_memory_for_prompt({"identity": {"language": {"value": "Spanish"}}})


def test_local_voice_uses_installed_languages_only():
    from core.offline_speech import _select_voice
    v = Mock()
    tokens = [Mock() for _ in range(3)]
    v.GetVoices.return_value = tokens
    for token, code in zip(tokens, ["40c", "809;9", "439"]):
        token.GetAttribute.return_value = code
    assert _select_voice(v, "English") and v.Voice is tokens[1]
    assert _select_voice(v, "Hindi") and v.Voice is tokens[2]
    assert not _select_voice(v, "Kannada")


@pytest.mark.parametrize("message,mood", [("ನನಗೆ ಅರ್ಥವಾಗುತ್ತಿಲ್ಲ", "confused"), ("ನನಗೆ ಸುಸ್ತಾಗಿದೆ", "tired"),
                                           ("ಧನ್ಯವಾದಗಳು", "grateful"), ("ಇದು ಕೆಲಸ ಮಾಡುತ್ತಿಲ್ಲ", "frustrated")])
def test_kannada_tone(message, mood):
    assert brain.emotion.detect_user_mood(message)[0] == mood


def test_offline_style_and_spoken_guard(local, monkeypatch):
    from ultimate.preferences import STYLES
    monkeypatch.setattr(offline, "disconnected", lambda: True)
    panel = Obj(prefs=Obj(style="Study coach"))
    events, spoken = [], []
    ui = Obj(_win=Obj(_ultimate=panel), ui_event=events.append)
    b = brain.Brain(ui=ui, bus=Mock(), name_fn=lambda: "Nova", speak_cb=spoken.append)
    def answer(msgs, **kw):
        assert "Reply in Kannada" in msgs[0]["content"]
        assert STYLES["Study coach"] in msgs[0]["content"]
        assert kw.get("only") == "local"
        kw["stream_cb"]("Bonjour, comment allez-vous ?\nSPOKEN: Bonjour")
        return Obj(tool_calls=[], text="")
    monkeypatch.setattr(brain.router, "chat", answer)
    assert b.handle("ನನಗೆ ಅರ್ಥವಾಗುತ್ತಿಲ್ಲ", source="offline_voice", speak=True) == languages.FALLBACK
    assert spoken == [languages.FALLBACK]
    assert all("Bonjour" not in ev.get("text", "") for ev in events)
