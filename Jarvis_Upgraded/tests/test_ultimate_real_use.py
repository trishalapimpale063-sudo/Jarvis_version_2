"""Ultimate made useful day to day (9 Dec 2026): Copilot apps the owner approves, the Your World dashboard and
Visual Hub drawing without AI. No test uses the network, an API key or a model."""
from dataclasses import replace
from datetime import datetime, timedelta
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ultimate.preferences import NEVER_COPILOT, Preferences, approved_apps, city
from ultimate.visual_spec import Visual, from_text


def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def window(process, title="Report", visible=True, minimized=False, hwnd=1):
    return SimpleNamespace(hwnd=hwnd, pid=hwnd, process_name=process, title=title, is_visible=visible,
                           is_minimized=minimized)


# ---- preferences --------------------------------------------------------------------------------------------------

def test_new_preferences_default_on_and_old_files_still_load(tmp_path):
    path = tmp_path / "ultimate.json"
    path.write_text(json.dumps({"preset": "Original HUD", "briefing": False, "tour_seen": True}), encoding="utf-8")
    prefs = Preferences.load(path)
    assert prefs.preset == "Original HUD" and prefs.tour_seen
    assert prefs.world_dashboard is True and prefs.weather_city == "" and prefs.copilot_apps == ()


def test_approved_apps_round_trip_and_bad_values_are_dropped(tmp_path):
    path = tmp_path / "ultimate.json"
    prefs = replace(Preferences(), copilot_apps=("chrome.exe", "winword.exe"), weather_city="Lisbon")
    prefs.save(path)
    assert Preferences.load(path) == prefs
    path.write_text(json.dumps({"copilot_apps": ["Chrome.EXE", "chrome.exe", "KeePass.exe", "..\\evil.exe", "notepad",
                                                 7, "x" * 80 + ".exe"], "weather_city": ["Lisbon"]}), encoding="utf-8")
    loaded = Preferences.load(path)
    assert loaded.copilot_apps == ("chrome.exe",) and loaded.weather_city == ""
    path.write_text(json.dumps({"copilot_apps": "chrome.exe"}), encoding="utf-8")
    assert Preferences.load(path).copilot_apps == ()


def test_approved_apps_never_include_password_or_sign_in_apps():
    assert approved_apps(sorted(NEVER_COPILOT)) == ()
    assert len(approved_apps([f"app{i}.exe" for i in range(60)])) == 40
    assert city("  New   Delhi ") == "New Delhi" and city("x" * 90) == "x" * 60 and city(None) == ""


# ---- Desktop Copilot ----------------------------------------------------------------------------------------------

def test_copilot_reads_added_apps_but_sensitive_screens_stay_blocked():
    from ultimate.copilot import allowed
    assert allowed(window("Code.exe"))                                   # built-in apps keep working
    assert not allowed(window("chrome.exe"))                             # nothing new without approval
    assert allowed(window("chrome.exe"), ("chrome.exe",))
    assert not allowed(window("chrome.exe", "Sign in - Google Accounts"), ("chrome.exe",))
    assert not allowed(window("chrome.exe", "New Incognito tab"), ("chrome.exe",))
    assert not allowed(window("chrome.exe", minimized=True), ("chrome.exe",))
    assert not allowed(window("keepass.exe"), ("keepass.exe",))         # blocked even if a settings file lists it
    assert not allowed(window("code.exe", "Unlock vault - VS Code"))


def test_candidate_apps_lists_each_new_app_once_and_skips_blocked_ones(monkeypatch):
    import anywhere.desktop
    import core.computer_observer
    from ultimate.copilot import candidate_apps
    monkeypatch.setattr(anywhere.desktop, "desktop_state", lambda: "online")
    monkeypatch.setattr(core.computer_observer, "list_windows", lambda: [
        window("WINWORD.EXE", "Plan.docx - Word"), window("winword.exe", "Other.docx - Word"),
        window("chrome.exe", "Password manager"), window("bitwarden.exe", "Bitwarden"),
        window("notepad.exe", "notes.txt"), window("excel.exe", "Budget", minimized=True),
        window("slack.exe", "general")])
    assert candidate_apps() == [("slack.exe", "general"), ("winword.exe", "Plan.docx - Word")]
    assert candidate_apps(("slack.exe",)) == [("winword.exe", "Plan.docx - Word")]
    monkeypatch.setattr(anywhere.desktop, "desktop_state", lambda: "offline")
    assert candidate_apps() == []


def test_copilot_dialog_approves_and_forgets_apps(monkeypatch):
    import anywhere.desktop
    import core.computer_observer
    from ultimate.copilot import Copilot
    app = qapp()
    monkeypatch.setattr(anywhere.desktop, "desktop_state", lambda: "online")
    monkeypatch.setattr(core.computer_observer, "list_windows", lambda: [window("winword.exe", "Plan.docx - Word")])
    apps = []
    dialog = Copilot(None, lambda *_: pytest.fail("nothing is explained in this test"), apps=lambda: tuple(apps),
                     approve=apps.append, forget=apps.clear)
    dialog.refresh()
    assert dialog.window_box.count() == 0 and "Approve another app" in dialog.status.text()
    assert not dialog.add_app("KeePass.exe") and apps == []
    assert dialog.add_app("WinWord.exe") and apps == ["winword.exe"]
    assert dialog.window_box.count() == 1 and "the apps you added: winword.exe." in dialog.status.text()
    dialog.forget_apps()
    assert apps == [] and dialog.window_box.count() == 0
    dialog.close()
    app.processEvents()


# ---- Your World ---------------------------------------------------------------------------------------------------

def test_scheduled_reads_reminders_written_by_the_reminder_action(tmp_path, monkeypatch):
    from actions import reminder
    from ultimate import world
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    now = datetime(2026, 12, 9, 10, 0, 0)
    for minutes, text in ((90, "Call the bank"), (30, "Stand up — stretch"), (-30, "Already fired")):
        when = now + timedelta(minutes=minutes)
        reminder._write_notify_script(f"JARVISReminder_{when:%Y%m%d_%H%M%S}_abc123", text, "windows")
    (world.reminder_folder() / "notes.py").write_text('message = "not a reminder"\n', encoding="utf-8")
    (world.reminder_folder() / "JARVISReminder_20261209_120000_ffffff.py").write_text("garbage", encoding="utf-8")
    assert world.scheduled(now=now) == [(datetime(2026, 12, 9, 10, 30), "Stand up — stretch"),
                                        (datetime(2026, 12, 9, 11, 30), "Call the bank")]
    assert world.scheduled(folder=tmp_path / "missing", now=now) == []


def test_weather_runs_only_on_request_in_cloud_mode_and_never_opens_a_browser(monkeypatch):
    import webbrowser
    from actions import weather_report
    from core import egress
    from ultimate import world
    monkeypatch.setattr(webbrowser, "open", lambda *_: pytest.fail("the dashboard must not open a browser"))
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    monkeypatch.setattr(weather_report, "locate", lambda *_: pytest.fail("local-only mode must not look up weather"))
    assert world.weather("Lisbon") == "Weather is off in local-only mode."
    assert world.weather("") == "Set a weather city in Experience settings."
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    monkeypatch.setattr(weather_report, "locate", lambda c: {"latitude": 1.0, "longitude": 2.0, "name": c})
    monkeypatch.setattr(weather_report, "fetch", lambda lat, lon: {"lat": lat})
    monkeypatch.setattr(weather_report, "build_report", lambda place, data, when: f"{place['name']} {data} {when}")
    assert world.weather("Lisbon") == "Lisbon {'lat': 1.0} today"

    def offline(*_):
        raise OSError("no network in tests")
    monkeypatch.setattr(weather_report, "fetch", offline)
    assert world.weather("Lisbon") == "Weather for Lisbon is unavailable right now."


def test_status_lines(monkeypatch):
    from core import egress
    from core.prime import registry
    from ultimate import world
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    assert world.jarvis_status("connected", True) == "AI mode: local only · Voice: connected (muted)"
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    assert world.jarvis_status("", False) == "AI mode: cloud · Voice: not started"

    class Package:
        def __init__(self, agent):
            self.agent = agent

        def verify(self):
            if self.agent == "muse":
                raise ValueError("Specialist package differs from the reviewed source")

    monkeypatch.setattr(registry, "Registry", lambda: SimpleNamespace(package=Package, root=Path(__file__).parent))
    assert world.specialists_verified() == (len(registry.VERSIONS) - 1, len(registry.VERSIONS))
    monkeypatch.setattr(registry, "Registry", lambda: SimpleNamespace(package=Package, root=Path("no-such-agents")))
    assert world.specialists_verified() is None
    assert isinstance(world.pc_status(), str)


def wait_for(app, row, seconds=5):
    import time
    deadline = time.monotonic() + seconds
    while "checking" in row.text() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.01)


def test_world_dashboard_says_when_specialists_are_missing_or_unreadable(monkeypatch):
    from ultimate import productivity, world
    app = qapp()
    monkeypatch.setattr(productivity.Notebook, "briefing", lambda self: [])
    monkeypatch.setattr(world, "scheduled", lambda: [])
    monkeypatch.setattr(world, "pc_status", lambda: "fine")
    dialog = productivity.World(None)
    monkeypatch.setattr(world, "specialists_verified", lambda: None)
    dialog.refresh(True)
    wait_for(app, dialog.section["pc"])
    assert dialog.section["specialists"].text() == "Specialists: the Agents folder was not found next to JARVIS."
    assert dialog.section["scheduled"].text() == "Scheduled: no upcoming Windows reminders."

    def broken():
        raise ValueError("unreadable manifest")
    monkeypatch.setattr(world, "specialists_verified", broken)
    dialog.refresh(True)
    wait_for(app, dialog.section["pc"])
    assert dialog.section["specialists"].text() == "Specialists: could not be checked."
    dialog.close()
    app.processEvents()


def test_world_dashboard_fills_every_section(monkeypatch):
    from ultimate import productivity, world
    app = qapp()
    monkeypatch.setattr(productivity.Notebook, "briefing", lambda self: ["To-do: water the plants"])
    monkeypatch.setattr(world, "scheduled", lambda: [(datetime(2026, 12, 9, 18, 0), "Call the bank")])
    monkeypatch.setattr(world, "specialists_verified", lambda: (10, 10))
    monkeypatch.setattr(world, "pc_status", lambda: "memory 40% used")
    monkeypatch.setattr(world, "jarvis_status", lambda connection, muted: f"Voice: {connection}")
    dialog = productivity.World(None, status=lambda: ("connected", False), city=lambda: "")
    dialog.refresh(False)
    assert "switched off" in dialog.heading.text() and not dialog.weather_button.isEnabled()
    dialog.refresh(True)
    wait_for(app, dialog.section["pc"])
    text = {key: row.text() for key, row in dialog.section.items()}
    assert text["today"] == "Today:\n  To-do: water the plants"
    assert text["scheduled"] == "Scheduled: Wed 09 Dec 18:00: Call the bank"
    assert text["specialists"] == "Specialists: 10 of 10 verified against their reviewed files."
    assert text["pc"] == "This PC: memory 40% used" and text["jarvis"] == "Voice: connected"
    assert not dialog.weather_button.isEnabled() and text["weather"] == ""
    dialog.close()
    app.processEvents()


# ---- Visual Hub without AI ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, kind, labels, extra", [
    ("Plan -> Build -> Ship", "flowchart", ["Plan", "Build", "Ship"], {"links": [[0, 1], [1, 2]]}),
    ("Idea → Plan; plan => Build\nBuild -> Idea", "flowchart", ["Idea", "Plan", "Build"],
     {"links": [[0, 1], [1, 2], [2, 0]]}),
    ("Jan: 4, Feb: 7.5, Mar: 1,200", "chart", ["Jan", "Feb", "Mar"], {"values": [4, 7.5, 1200]}),
    ("title: Margin\nQ1 = 12%\nQ2 = -3", "chart", ["Q1", "Q2"], {"values": [12, -3], "title": "Margin"}),
    ("Jarvis: voice, memory, agents", "map", ["Jarvis", "voice", "memory", "agents"],
     {"links": [[0, 1], [0, 2], [0, 3]]}),
    ("Wake, Listen, Answer", "flowchart", ["Wake", "Listen", "Answer"], {"links": [[0, 1], [1, 2]]}),
])
def test_text_becomes_a_valid_visual_without_ai(text, kind, labels, extra):
    doc = from_text(text)
    assert doc["kind"] == kind and doc["labels"] == labels
    assert {k: doc[k] for k in extra} == extra
    assert "No AI" in doc["explanation"]
    Visual.parse(json.dumps(doc))


@pytest.mark.parametrize("text", ["", "hello", "Explain how photosynthesis works", "A -> ", " -> B",
                                  ", ".join(f"Item {i}: {i}" for i in range(17)), "x" * 60 + " -> y",
                                  "Show the stages of a startup, from idea to IPO",       # a sentence for the AI
                                  "Note: show the stages of a startup, from idea to IPO"])
def test_text_that_does_not_fit_gets_a_clear_message(text):
    with pytest.raises(ValueError):
        from_text(text)


def test_draw_locally_never_calls_the_model(monkeypatch):
    from core import llm_router
    from ultimate.visuals import VisualHub
    app = qapp()
    monkeypatch.setattr(llm_router, "chat", lambda *_a, **_k: pytest.fail("drawing locally must not call a model"))
    hub = VisualHub()
    hub.ask.setText("Plan -> Build -> Ship")
    hub.ask.returnPressed.emit()
    assert json.loads(hub.editor.toPlainText())["labels"] == ["Plan", "Build", "Ship"]
    assert "No AI" in hub.status.text()
    hub.ask.setText("hello")
    hub.local_button.click()
    assert "Plan -> Build -> Ship" in hub.status.text()
    hub.close()
    app.processEvents()


def test_a_slow_ai_result_cannot_replace_a_newer_local_drawing():
    from ultimate.visuals import VisualHub
    app = qapp()
    hub = VisualHub()
    stale = hub.request + 1                  # the token an AI request started now would carry
    hub.request = stale
    hub.ask.setText("Plan -> Build -> Ship")
    hub.draw_local()                         # the owner draws locally while the AI is still working
    ai = json.dumps({"kind": "flowchart", "title": "From AI", "labels": ["A", "B"], "links": [[0, 1]]})
    hub.generated.emit(ai, "", stale)
    app.processEvents()
    assert json.loads(hub.editor.toPlainText())["labels"] == ["Plan", "Build", "Ship"]
    assert hub.generate_button.isEnabled()
    hub.generated.emit(ai, "", hub.request)  # a current result is still applied
    app.processEvents()
    assert json.loads(hub.editor.toPlainText())["title"] == "From AI"
    hub.close()
    app.processEvents()


# ---- review findings (9 Dec 2026) ---------------------------------------------------------------------------------

@pytest.mark.parametrize("title", ["Login - Google Chrome", "Signin", "Saved Passwords - Settings",
                                   "Credentials - Azure Portal", "Secrets - GitHub", "InPrivate - Microsoft Edge",
                                   "Two-factor authentication", "Log on to Windows", "Enter your OTP",
                                   "Verification code - Outlook", "Passkeys - Settings"])
def test_sign_in_and_password_screens_stay_blocked_in_approved_apps(title):
    from ultimate.copilot import allowed
    assert not allowed(window("chrome.exe", title), ("chrome.exe",))


@pytest.mark.parametrize("title", ["Plan.docx - Word", "Plugin manager - VS Code", "Signing a PDF - Acrobat",
                                   "Catalog index - Excel", "Logout complete"])
def test_ordinary_titles_are_not_blocked(title):
    from ultimate.copilot import allowed
    assert allowed(window("chrome.exe", title), ("chrome.exe",))


def test_hosts_of_many_apps_and_unknown_processes_are_not_offered(monkeypatch):
    import anywhere.desktop
    import core.computer_observer
    from ultimate.copilot import candidate_apps
    monkeypatch.setattr(anywhere.desktop, "desktop_state", lambda: "online")
    monkeypatch.setattr(core.computer_observer, "list_windows", lambda: [
        window("unknown", "Protected"), window("ApplicationFrameHost.exe", "Settings"),
        window("explorer.exe", "Downloads"), window("pythonw.exe", "Some tool"), window("NordPass.exe", "Vault"),
        window("figma.exe", "Design")])
    assert candidate_apps() == [("figma.exe", "Design")]
    assert approved_apps(["applicationframehost.exe", "explorer.exe", "python.exe", "figma.exe"]) == ("figma.exe",)


@pytest.mark.parametrize("answer, approved", [("yes", ["figma.exe"]), ("no", [])])
def test_approving_an_app_asks_first(monkeypatch, answer, approved):
    import anywhere.desktop
    import core.computer_observer
    from PyQt6.QtWidgets import QInputDialog, QMessageBox
    from ultimate.copilot import Copilot
    app = qapp()
    monkeypatch.setattr(anywhere.desktop, "desktop_state", lambda: "online")
    monkeypatch.setattr(core.computer_observer, "list_windows", lambda: [window("figma.exe", "Design")])
    offered = []
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(
        lambda parent, title, text, items, *a: (offered.extend(items) or items[0], True)))
    asked = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda parent, title, text, *a: (
        asked.append(text), QMessageBox.StandardButton.Yes if answer == "yes" else QMessageBox.StandardButton.No)[1]))
    apps = []
    dialog = Copilot(None, lambda *_: None, apps=lambda: tuple(apps), approve=apps.append, forget=apps.clear)
    dialog.choose_app()
    assert offered == ["figma.exe  ·  Design"] and "figma.exe" in asked[0] and "never in the background" in asked[0]
    assert apps == approved
    dialog.close()
    app.processEvents()


def wait(app, seconds=.4):
    import time
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(.01)


def test_refresh_button_respects_the_off_switch_and_never_checks_weather(monkeypatch):
    from ultimate import productivity, world
    app = qapp()
    monkeypatch.setattr(world, "weather", lambda city: pytest.fail("refresh must never check the weather"))
    monkeypatch.setattr(world, "scheduled", lambda: pytest.fail("switched off: nothing is read"))
    dialog = productivity.World(None, city=lambda: "Lisbon", enabled=lambda: False)
    dialog.refresh_button.click()
    assert "switched off" in dialog.heading.text() and not dialog.weather_button.isEnabled()
    monkeypatch.setattr(world, "scheduled", lambda: [])
    monkeypatch.setattr(world, "specialists_verified", lambda: (10, 10))
    monkeypatch.setattr(world, "pc_status", lambda: "fine")
    monkeypatch.setattr(productivity.Notebook, "briefing", lambda self: [])
    dialog.enabled = lambda: True
    dialog.refresh_button.click()
    wait_for(app, dialog.section["pc"])
    assert dialog.section["pc"].text() == "This PC: fine" and dialog.weather_button.isEnabled()
    dialog.close()
    app.processEvents()


def test_switching_off_discards_results_still_on_their_way(monkeypatch):
    import threading
    from ultimate import productivity, world
    app = qapp()
    release = threading.Event()
    monkeypatch.setattr(productivity.Notebook, "briefing", lambda self: [])
    monkeypatch.setattr(world, "scheduled", lambda: [])
    monkeypatch.setattr(world, "specialists_verified", lambda: (10, 10))
    monkeypatch.setattr(world, "pc_status", lambda: (release.wait(5), "late")[1])
    monkeypatch.setattr(world, "weather", lambda city: (release.wait(5), "Sunny")[1])
    dialog = productivity.World(None, city=lambda: "Lisbon")
    dialog.refresh(True)
    dialog.check_weather()
    assert not dialog.weather_button.isEnabled()          # one weather check at a time
    dialog.refresh(False)
    release.set()
    wait(app)
    assert all(row.text() == "" for row in dialog.section.values())
    dialog.close()
    app.processEvents()


def test_a_weather_result_for_an_old_city_is_dropped(monkeypatch):
    import threading
    from ultimate import productivity, world
    app = qapp()
    release = threading.Event()
    monkeypatch.setattr(productivity.Notebook, "briefing", lambda self: [])
    monkeypatch.setattr(world, "scheduled", lambda: [])
    monkeypatch.setattr(world, "specialists_verified", lambda: (10, 10))
    monkeypatch.setattr(world, "pc_status", lambda: "fine")
    monkeypatch.setattr(world, "weather", lambda city: (release.wait(5), f"Sunny in {city}")[1])
    city = ["Lisbon"]
    dialog = productivity.World(None, city=lambda: city[0])
    dialog.refresh(True)
    dialog.check_weather()
    city[0] = "Oslo"
    dialog.refresh(True)
    release.set()
    wait(app)
    assert dialog.section["weather"].text() == ""
    dialog.check_weather()
    wait_for(app, dialog.section["weather"])
    wait(app)
    assert dialog.section["weather"].text() == "Weather: Sunny in Oslo"
    dialog.close()
    app.processEvents()
