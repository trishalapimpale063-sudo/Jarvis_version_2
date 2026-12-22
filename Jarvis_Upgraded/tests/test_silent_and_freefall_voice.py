"""Silent mode (core/silent.py), 17 Dec 2026. No audio. Freefall mode has its own tests (test_freefall_agent.py)."""
import threading
from types import SimpleNamespace

import pytest

from core import silent
from core.command_router import route


@pytest.fixture(autouse=True)
def voice_on():
    silent.set_silent(False)
    yield
    silent.set_silent(False)


@pytest.mark.parametrize("said, want", [
    ("please be silent and work as I say", True), ("Jarvis, be quiet", True), ("silent mode", True),
    ("turn on silent mode", True), ("stop talking and just do it", True), ("work silently", True),
    ("don't talk, just open notepad", True), ("chup raho", True), ("be quiet for a sec", True),
    ("you can talk again", False), ("silent mode off", False), ("turn off silent mode", False), ("speak again", False),
    ("stop talking", None), ("keep quiet about this", None), ("stop talking to him", None), ("open notepad", None),
    ("I watched a silent movie", None),
])
def test_commands(said, want):
    assert silent.command(said) is want


def test_listeners_hear_each_change_once():
    seen = []
    fn = lambda on, source: seen.append((on, source))       # noqa: E731
    silent.subscribe(fn)
    try:
        assert silent.set_silent(True, "voice") and not silent.set_silent(True, "voice")
        assert silent.active() and silent.set_silent(False, "chat")
        assert seen == [(True, "voice"), (False, "chat")]
    finally:
        silent.unsubscribe(fn)


def test_typed_silent_mode_goes_through_the_tool():
    from actions.silent_mode import silent_mode
    assert route("please be silent and work as I say") == ("silent_mode", {"action": "on", "source": "chat"})
    assert route("you can talk again") == ("silent_mode", {"action": "off", "source": "chat"})
    assert silent_mode({"action": "on", "source": "chat"}).startswith("Silent mode is on") and silent.active()
    assert silent_mode({"action": "status"}) == "Silent mode is on."
    assert silent_mode({"action": "off"}).startswith("Silent mode is off") and not silent.active()


def test_main_drops_audio_and_spoken_summaries_while_silent():
    import main
    src = open(main.__file__, encoding="utf-8").read()
    assert "elif _silent.active():" in src and "_silent.set_silent(_quiet, \"voice\")" in src
    jarvis = SimpleNamespace(_local_mic=None, _loop=object(), session=object(), _wake_enabled=False, _awake=True,
                             ui=SimpleNamespace(muted=False))
    silent.set_silent(True)
    assert main.JarvisLive._speak_answer(jarvis, "an answer") is None          # returns before touching the session
    assert main.JarvisLive.speak(jarvis, "hello") is None
