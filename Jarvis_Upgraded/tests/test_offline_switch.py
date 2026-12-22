"""Loss of connectivity, provider recovery and local speech in the isolated test copy."""
import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core import egress, offline, offline_speech, llm_router as router
from core.providers import local_provider as local


@pytest.fixture
def mode(monkeypatch):
    data = SimpleNamespace(online=False, calls=[], settings={}, outputs=[])
    monkeypatch.setattr(offline, "connectivity", lambda: data.online)
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    monkeypatch.setattr(router.cfg, "get_pref", lambda k, default=None: data.settings.get(k, default))
    monkeypatch.setattr(router.cfg, "get_brain_priority", lambda: [])
    monkeypatch.setattr(router, "_down_until", {})
    monkeypatch.setattr(router, "_sticky", {})
    monkeypatch.setattr(router, "available", lambda: ["openai", "gemini"])
    monkeypatch.setattr(local, "candidates", lambda: [("ollama", local.OLLAMA)])
    monkeypatch.setattr(local, "prepare", Mock())
    monkeypatch.setattr(router, "pick_models", lambda p, *a, **k: ["ollama::qwen2.5:1.5b" if p == "local" else "mock"])
    def reply(p, m, msgs, tools, stream, *args):
        data.calls.append(p)
        if stream:
            stream(p)
        if data.outputs and data.outputs.pop(0) == "fail":
            raise router.LLMError("connection lost", "network")
        return router.LLMResult(provider=p, model=m, text=p)
    monkeypatch.setattr(router, "_call", reply)
    return data


def test_offline_skips_cloud_discovery_then_restores_it(mode, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(router, "available", lambda: pytest.fail("cloud discovery while offline"))
        assert router.chat([]).provider == "local"
        assert router.race([]).provider == "local"
    mode.online = True
    assert router.chat([]).provider == "openai"
    assert mode.calls == ["local", "local", "openai"]


def test_online_does_not_start_ollama(mode):
    mode.online = True
    assert router.chat([]).provider == "openai"
    local.prepare.assert_not_called()


def test_mid_stream_drop_removes_partial_answer_before_ollama(mode):
    mode.online = True
    mode.outputs = ["fail"]
    parts = []
    assert router.chat([], stream_cb=parts.append).provider == "local"
    assert parts == ["openai", router.RESET, "local"]
    assert router.chat([]).provider == "openai"
    assert mode.calls == ["openai", "local", "openai"]


def test_no_incompatible_vision_or_cloud_impersonation(mode):
    with pytest.raises(router.LLMError, match="images"):
        router.chat([], need_vision=True)
    with pytest.raises(router.LLMError, match="internet"):
        router.chat([], only="gemini")
    assert not mode.calls


def test_disabled_fallback_and_cancellation(mode):
    mode.settings["local_ai_fallback"] = False
    with pytest.raises(router.LLMError, match="internet"):
        router.chat([])
    mode.settings.clear()
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(router.LLMError, match="cancelled"):
        router.chat([], cancel=cancel)
    local.prepare.assert_not_called()
    assert mode.calls == []


def test_local_voice_cannot_confirm_or_dispatch_actions(mode, monkeypatch):
    from core.brain import Brain
    bus = Mock()
    b = Brain(bus=bus, name_fn=lambda: "Nova")
    mode.online = True   # a connection restored during dictation must not receive that utterance
    assert b.handle("open a program", source="offline_voice", speak=False) == "local"
    assert mode.calls == ["local"]
    bus.declarations.assert_not_called()
    bus.execute.assert_not_called()


def test_catalog_excludes_remote_models_and_embeddings(monkeypatch):
    session = Mock()
    session.__enter__ = lambda *a: session
    session.__exit__ = lambda *a: None
    session.get.return_value.json.return_value = {"models": [
        {"name": "qwen3:32b"}, {"name": "qwen2.5:1.5b"}, {"name": "qwen3:4b"},
        {"name": "tiny", "remote_model": "remote"}, {"name": "nomic-embed-text"},
        {"name": "qwen3:cloud"}, {"name": "abc", "remote_host": "elsewhere"}]}
    monkeypatch.setattr(local, "_client", lambda: session)
    server = local._installed(1)
    assert local.chat_models(server) == ["ollama::qwen3:4b", "ollama::qwen2.5:1.5b", "ollama::qwen3:32b"]
    assert session.get.call_args.kwargs["allow_redirects"] is False


def test_installed_model_waits_for_ready_catalog_and_reuses_server(monkeypatch):
    local.reset()
    monkeypatch.setattr(local, "candidates", lambda: [("ollama", local.OLLAMA)])
    monkeypatch.setattr(offline, "start", Mock(return_value=True))
    monkeypatch.setattr(offline, "listening", lambda: True)
    monkeypatch.setattr(local, "_installed", Mock(side_effect=[local.requests.Timeout(),
                         local.Server("ollama", local.OLLAMA, ["qwen2.5:1.5b"])]))
    try:
        local.prepare()
        local.prepare()
        assert local.chat_models() == ["ollama::qwen2.5:1.5b"]
        assert local._installed.call_count == 2
        offline.start.assert_called_once()
    finally:
        local.reset()


def test_audio_buffer_is_bounded_and_reset_on_mute():
    buf = offline_speech.Utterance()
    end = {"type": "vad_end"}
    buf.feed({"data": b"first"})
    buf.reset()
    assert buf.feed(end) == b""
    buf.feed({"data": b"x" * 520000})
    assert buf.feed(end) == b""
    buf.feed({"data": b"abc"})
    buf.feed({"data": b"def"})
    assert buf.feed(end) == b"abcdef"


def test_offline_mic_pins_source_and_discards_late_audio(mode, monkeypatch):
    import main
    j = main.JarvisLive.__new__(main.JarvisLive)
    j._awake, j._phone_active, j._local_mic = True, False, object()
    j._asst_name = "Nova"
    j.ui = Mock(muted=False)
    j._brain = Mock()
    j._brain.handle.return_value = "Answer"
    stop = threading.Event()
    monkeypatch.setattr(main, "get_speak_answers", lambda: False)
    monkeypatch.setattr(offline_speech, "transcribe", Mock(return_value="what is a cloud"))
    asyncio.run(j._offline_question(b"pcm", stop, False))
    j._brain.handle.assert_called_once_with("what is a cloud", source="offline_voice", speak=False)
    j.ui.muted = True
    asyncio.run(j._offline_question(b"pcm", stop, False))
    offline_speech.transcribe.assert_called_once()
    j.ui.muted = False
    offline_speech.transcribe.side_effect = lambda _: (stop.set(), "old question")[1]
    asyncio.run(j._offline_question(b"pcm", stop, False))
    assert j._brain.handle.call_count == 1


def test_desktop_monitor_switches_to_local_then_back_without_restarting(mode, monkeypatch):
    import main
    j = main.JarvisLive.__new__(main.JarvisLive)
    j._ever_connected = True
    j._awake = True
    j._wake_enabled = j._is_speaking = False
    j._ultimate = SimpleNamespace(state=SimpleNamespace())
    j._local_mic = j._local_reply = None
    j._local_stop = threading.Event()
    j._local_audio = offline_speech.Utterance()
    j.session = object()
    states = []
    j.ui = Mock(muted=False)
    monkeypatch.setattr(local, "prepare_desktop", Mock(return_value="ollama::qwen2.5:1.5b"))
    async def run():
        done = asyncio.Event()
        def show(state):
            states.append(state)
            if state == "local":
                assert j._local_mic is not None
                j._local_audio.feed({"data": b"private"})
                mode.online = True
            elif state == "connected":
                done.set()
        j.ui.set_connection_status = show
        runner = asyncio.create_task(j._run_conn_badge())
        try:
            await asyncio.wait_for(done.wait(), timeout=8)
        finally:
            runner.cancel()
            await asyncio.gather(runner, return_exceptions=True)
    asyncio.run(run())
    assert states == ["preparing", "local", "connected"]
    assert j._local_mic is None and not j._local_audio.pcm and j._local_stop.is_set()
    assert "qwen2.5:1.5b" in j._ultimate.state.local_model
    local.prepare_desktop.assert_called_once()


def test_existing_server_is_not_restarted_or_stopped(monkeypatch):
    monkeypatch.delenv("JARVIS_LOCAL_AI_DISCOVERY", raising=False)
    monkeypatch.setattr(offline, "listening", lambda: True)
    monkeypatch.setattr(offline, "installation", lambda: pytest.fail("existing server"))
    monkeypatch.setattr(offline, "_owned", None)
    assert offline.start()
    offline.shutdown()


def test_unsupported_connectivity_hint_expires(monkeypatch):
    monkeypatch.setattr(offline, "connectivity", lambda: None)
    monkeypatch.setattr(offline, "_lost_until", 0.)
    now = [100.]
    monkeypatch.setattr(offline.time, "monotonic", lambda: now[0])
    assert not offline.disconnected()
    offline.note_connection(False)
    assert offline.disconnected()
    now[0] += 8
    assert not offline.disconnected()
    offline.note_connection(False)
    offline.note_connection(True)
    assert not offline.disconnected()
