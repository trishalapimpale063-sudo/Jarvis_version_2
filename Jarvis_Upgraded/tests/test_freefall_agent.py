"""The shortcut only starts the user's native companion. No microphone or provider in tests."""
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core import freefall_agent as ff
from core.command_router import route


@pytest.mark.parametrize("words", [
    "initialize my free fall", "Initialise my Freefall.", "Hey Jarvis, initialize my free fall!",
    "hey just initialize my free fall", "please start freefall", "Start Free-Fall",
])
def test_native_start(words):
    assert ff.command(words) == ("start", "")
    assert route(words) == ("freefall", {"action": "start"})


@pytest.mark.parametrize("words", [
    "don't initialize my free fall", "explain freefall", "search for how to start freefall",
    "type initialize my free fall", "open calculator", "cancel this task",
])
def test_no_launch(words):
    assert ff.command(words) is None


def test_shortcut_matches_native_entry_point(monkeypatch):
    monkeypatch.setattr(ff.Path, "is_file", lambda self: True)
    monkeypatch.setenv("JARVIS_TEST", "private")
    monkeypatch.setenv("TEST_API_KEY", "private")
    popen = Mock()
    monkeypatch.setattr(ff.subprocess, "Popen", popen)
    ff.launch()
    args, kw = popen.call_args
    assert args[0] == [str(ff.PYTHON), "-m", "freefall_windows"]
    assert kw["cwd"] == str(ff.HOME)
    assert "JARVIS_TEST" not in kw["env"] and "TEST_API_KEY" not in kw["env"]
    assert not kw.get("shell")


def test_duplicate_start_and_mic_return(monkeypatch):
    app = ff.Companion()
    running, stopped = threading.Event(), threading.Event()
    running.set()
    changes = []
    app.changed = lambda on: (changes.append(on), stopped.set() if not on else None)
    child = SimpleNamespace(poll=lambda: None if running.is_set() else 0)
    launch = Mock(return_value=child)
    monkeypatch.setattr(ff, "launch", launch)
    monkeypatch.setattr(ff, "running", lambda: bool(launch.called and running.is_set()))
    app.start()
    assert app.active
    app.start()
    launch.assert_called_once()
    running.clear()
    assert stopped.wait(3)
    assert not app.active and changes == [True, False]


def test_launch_failure_does_not_mute_or_use_a_different_copy(monkeypatch):
    app = ff.Companion()
    monkeypatch.setattr(ff, "running", lambda: False)
    monkeypatch.setattr(ff, "launch", Mock(side_effect=FileNotFoundError("missing")))
    assert "missing" in app.start() and not app.active


@pytest.mark.parametrize("muted", [True, False])
def test_temporary_microphone_handoff_preserves_saved_mute(muted):
    from ui import JarvisUI
    from main import JarvisLive
    live = JarvisLive.__new__(JarvisLive)
    live.ui = JarvisUI.__new__(JarvisUI)
    live.ui._win = SimpleNamespace(_muted=muted)
    live.ui.write_log = Mock()
    live._on_mute_changed = Mock()
    live._on_freefall_change(True)
    assert live.ui.muted and live.ui._win._muted == muted
    live._on_freefall_change(False)
    assert live.ui.muted == muted
