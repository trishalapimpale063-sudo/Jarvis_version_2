"""Exercise the real desktop controls in the disposable test copy, without a model."""
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from core import quick_answers
from core.brain import Brain
from memory import config_manager as config
from memory.conversation_manager import clear_conversation, load_conversation
from ultimate import preferences


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    import ui
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(preferences, "PATH", tmp_path / "appearance.json")
    initial = config.load_api_keys()
    config._write_config(dict(initial, assistant_name="JARVIS"))
    clear_conversation()
    win = ui.MainWindow("face.png")
    win.show()
    app.processEvents()
    try:
        yield win
    finally:
        win.close()
        config._write_config(initial)
        clear_conversation()
        app.processEvents()


def test_settings_rename_reaches_chat_voice_and_restart(desktop):
    import ui
    from main import JarvisLive

    live = SimpleNamespace(_asst_name="JARVIS", request_reconnect=Mock())
    desktop.on_voice_change = lambda: JarvisLive._on_voice_change(live)
    orb = desktop._ultimate.orb
    orb.settings.click()
    settings = desktop._settings_modal
    settings._tab_btns[1].click()
    form = settings._page_customize.findChild(ui.CustomizeOverlay)
    form._name_input.setText("  Luna Rae  ")
    form._save()
    assert not settings.isVisible()
    assert config.get_pref("assistant_name") == live._asst_name == "Luna Rae"
    live.request_reconnect.assert_called_once()
    assert live.request_reconnect.call_args.kwargs["keep_context"] is False
    live._resume_handle = None
    live._enhanced_live = False
    live._hall_settings = True
    live._action_registry = live._plugin_registry = SimpleNamespace(get_tool_declarations=lambda: [])
    instruction = JarvisLive._build_config(live).system_instruction
    assert "Your name is Luna Rae." in instruction
    assert "Iron Man's JARVIS" not in instruction
    assert desktop.windowTitle().startswith("Luna Rae")
    assert orb.brand.text() == desktop._sidebar._brand.text() == desktop._title_lbl.text() == "Luna Rae"
    assert "Luna Rae" in orb.caption.text() and "Luna Rae" in desktop._composer.edit.placeholderText()
    assert "Luna Rae" in Brain().system_prompt()
    assert "Luna Rae" in Brain().handle("Hey Luna Rae, what is your name?", speak=False)
    assert "x = 6" in Brain().handle("Luna Rae, solve 2x + 5 = 17.", speak=False)
    desktop._chat_area.stream_begin()
    desktop._chat_area.stream_end("An earlier reply mentioning JARVIS.")
    message = desktop._chat_area._message_widgets[-1]
    assert message._name_lbl.text() == "Luna Rae"
    desktop._apply_name_update("Astra", "")
    assert message._name_lbl.text() == "Astra"
    assert message._content == "An earlier reply mentioning JARVIS."
    desktop._on_composer_send("talk to athena")
    desktop._apply_name_update("Nova", "")
    assert "ATHENA" in desktop._composer.edit.placeholderText()
    desktop._on_composer_send("return to Nova")
    assert desktop._prime_agent is None and "Nova" in desktop._composer.edit.placeholderText()
    second = ui.MainWindow("face.png")
    try:
        assert second._assistant_name == "Nova"
        assert second._ultimate.orb.brand.text() == "Nova"
        second._apply_name_update("  ", "")
        assert config.get_pref("assistant_name") == "JARVIS"
    finally:
        second.close()


def test_send_transition_stream_and_new_chat(desktop):
    orb = desktop._ultimate.orb
    chat = desktop._chat_area
    assert orb.active and orb.hero.isVisible()
    orb.cards[0].click()
    assert "research" in orb.composer.edit.toPlainText() and not load_conversation()
    orb.composer.edit.setPlainText("Explain recursion.")
    orb.composer._send_btn.click()
    chat.stream_begin()
    chat.stream_update("*Thinking…*")
    QTest.qWait(40)
    assert orb._intro.endValue() == 1.
    orb._intro.setCurrentTime(orb._intro.duration())
    QApplication.processEvents()
    msg = chat._stream_w
    assert orb.progress == 1 and not orb.hero.isVisible()
    assert msg._dots.isVisible() and msg._dots.timer.isActive()
    chat.stream_update("A function")
    assert msg._dots.isHidden() and not msg._dots.timer.isActive()
    chat.stream_end("A function calls itself.")
    assert not msg._body_widgets[0].isHidden()
    assert [row["content"] for row in load_conversation()] == ["Explain recursion.", "A function calls itself."]
    orb.start.click()
    orb._intro.setCurrentTime(orb._intro.duration())
    QApplication.processEvents()
    assert orb.hero.isVisible() and orb.progress == 0
    assert len(orb._recent) == 1
    orb._recent[0].click()
    assert chat.isVisible()
    orb.start.click()
    desktop._on_composer_send("Next question")
    assert [m._content for m in chat._message_widgets] == ["Next question"]
    orb.history_button.click()
    assert any(m._content == "Explain recursion." for m in chat._message_widgets)


def test_preset_switch_and_still_mode(desktop):
    p = desktop._ultimate
    p.apply(replace(p.prefs, preset="Original HUD"))
    assert desktop.hud.isVisible() and desktop._sidebar.isVisible()
    p.apply(replace(p.prefs, preset="Voice orb", power="Still"))
    desktop.resize(880, 580)
    QApplication.processEvents()
    assert p.orb.side.isVisible() and not p.canvas._timer.isActive()
    assert p.orb.hero.geometry().bottom() < p.orb.composer.y()
    assert p.orb.composer.geometry().bottom() < p.orb.cards[0].y()
    desktop._on_composer_send("Hello")
    assert p.orb.progress == 1.
    desktop._chat_area.stream_begin()
    assert not desktop._chat_area._stream_w._dots.timer.isActive()
    desktop._chat_area.stream_end("Hello!")


@pytest.mark.parametrize("name", ["Astra", "Blue Sky", "ಆಶಾ", "अनया", "A.I."])
def test_addressed_identity_is_local(name):
    assert name in quick_answers.answer(f"Hey {name}, who are you?", name=name)
    assert name in quick_answers.answer(f"Are you {name}?", name=name)
    assert name in quick_answers.answer(f"{name}!", name=name)
