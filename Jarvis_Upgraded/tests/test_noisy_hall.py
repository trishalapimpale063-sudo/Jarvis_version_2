"""What a noisy exhibition hall broke on 20 Dec 2026: the language guess, cancelled answers and the email loop.
The microphone side is in tests/test_voice_real_paths.py. No network, browser or microphone is used."""
from unittest.mock import patch

import pytest

import main
from tests.test_voice_real_paths import DummyUI


def test_gemini_is_told_which_languages_to_expect_and_the_hint_can_be_dropped():
    with patch.dict(vars(main._BUS)):
        jarvis = main.JarvisLive(DummyUI())
        config = jarvis._build_config()
        assert config.input_audio_transcription.language_codes == ["en-IN", "hi-IN", "kn-IN"]
        assert "never as any other" in str(config.system_instruction)
        assert config.realtime_input_config.activity_handling.value == "NO_INTERRUPTION"      # noise never cancels an answer
        jarvis._hall_settings = False                                        # a server that refuses it: as before
        plain = jarvis._build_config()
        assert not plain.input_audio_transcription.language_codes and plain.realtime_input_config.activity_handling is None


def test_gmail_opens_where_the_user_is_signed_in_and_says_not_to_open_it_again(monkeypatch):
    import webbrowser
    from actions import email_control
    from core import sites
    opened = []
    monkeypatch.setattr(email_control, "_get_outlook_app", lambda: None)
    monkeypatch.setattr(webbrowser, "open", lambda *_a, **_k: pytest.fail("Windows' default browser was used"))
    monkeypatch.setattr(sites, "open_page", lambda url, **kw: opened.append((url, kw["site"].key)) or
                        {"ok": True, "summary": "", "title": "Gmail", "browser": "chrome"})
    answer = email_control.search_email(query="meeting")
    assert opened == [("https://mail.google.com/mail/u/0/#search/meeting", "gmail")]
    assert "search for 'meeting' in chrome" in answer and "do not open it again" in answer
    assert "Opened Gmail in chrome" in email_control.open_inbox()
    assert "ONCE" in email_control.open_email()
