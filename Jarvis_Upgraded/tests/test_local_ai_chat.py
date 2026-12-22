"""AI on this PC as a normal chat brain (core/providers/local_provider.py, ported from OpenJarvis's engines):
local-only mode answers instead of refusing, cloud mode falls back to it, tools work, and the egress contract decides
which local servers may be used. A tiny OpenAI-compatible server in this process stands in for Ollama / LM Studio."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from core import egress, llm_router as R
from core.providers import local_provider as L

MODELS = ["nomic-embed-text:latest", "llama3.2:3b", "qwen2.5:7b", "llava:7b"]


class _Fake(BaseHTTPRequestHandler):
    seen: list = []

    def log_message(self, *a):
        pass

    def _json(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._json({"data": [{"id": m} for m in MODELS]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Fake.seen.append(body)
        q = body["messages"][-1].get("content") or ""
        if body.get("tools") and "weather" in str(q):
            msg = {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                   "function": {"name": "weather_report", "arguments": json.dumps({"city": "Pune"})}}]}
        else:
            msg = {"role": "assistant", "content": f"local answer from {body['model']}"}
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            chunk = {"choices": [{"index": 0, "delta": msg, "finish_reason": None}]}
            if "tool_calls" in msg:
                chunk["choices"][0]["delta"]["tool_calls"] = [dict(msg["tool_calls"][0], index=0)]
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
            return
        self._json({"choices": [{"index": 0, "message": msg, "finish_reason": "stop"}]})


@pytest.fixture
def server(monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/v1"
    prefs = {"local_ai_url": url}
    real = R.cfg.get_pref
    monkeypatch.setattr(L.cfg, "get_pref", lambda k, d=None: prefs.get(k, real(k, d)))
    monkeypatch.setattr(R, "available", lambda: [])          # no cloud keys unless a test says so
    monkeypatch.setattr(R, "_sticky", {})
    _Fake.seen = []
    L.reset()
    R.reset_health()
    yield prefs
    srv.shutdown()
    L.reset()


def test_discovery_ranks_chat_models_and_skips_embeddings(server):
    models = L.chat_models()
    assert models[0] == "custom::qwen2.5:7b" and not any("embed" in m for m in models)
    assert L.supports("custom::llava:7b", tools=False, vision=True) and not L.supports("custom::qwen2.5:7b", False, True)


def test_chosen_model_comes_first(server):
    server["local_ai_model"] = "llama3.2:3b"
    assert L.chat_models()[0] == "custom::llama3.2:3b"


def test_local_only_mode_answers_with_the_local_model(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    monkeypatch.setattr(egress, "allowed_destination", lambda h, p: True)
    res = R.chat([{"role": "user", "content": "write a short poem about rain"}])
    assert res.provider == "local" and "local answer from qwen2.5:7b" in res.text


def test_local_only_streams(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    monkeypatch.setattr(egress, "allowed_destination", lambda h, p: True)
    got = []
    res = R.chat([{"role": "user", "content": "hello"}], stream_cb=got.append)
    assert "".join(got).startswith("local answer") and res.text.startswith("local answer")


def test_local_tool_calls_are_parsed(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    monkeypatch.setattr(egress, "allowed_destination", lambda h, p: True)
    tools = [{"name": "weather_report", "description": "weather", "parameters": {"type": "OBJECT",
              "properties": {"city": {"type": "STRING"}}, "required": ["city"]}}]
    res = R.chat([{"role": "user", "content": "what's the weather in Pune"}], tools=tools)
    assert res.tool_calls and res.tool_calls[0]["name"] == "weather_report" and res.tool_calls[0]["args"] == {"city": "Pune"}
    assert _Fake.seen[-1]["tools"][0]["function"]["name"] == "weather_report"


def test_local_only_never_uses_a_server_egress_refuses(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    monkeypatch.setattr(egress, "allowed_destination", lambda h, p: False)
    with pytest.raises(R.LocalOnlyError) as err:
        R.chat([{"role": "user", "content": "hi"}])
    assert "local-only" in str(err.value).lower() and "ollama" in str(err.value).lower()
    assert _Fake.seen == []


def test_local_only_still_refuses_a_named_cloud_provider(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    monkeypatch.setattr(egress, "allowed_destination", lambda h, p: True)
    with pytest.raises(R.LocalOnlyError):
        R.chat([{"role": "user", "content": "q"}], only="gemini")


def test_cloud_mode_falls_back_to_local_when_no_cloud_key_works(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    res = R.chat([{"role": "user", "content": "hello"}])
    assert res.provider == "local"


def test_fallback_can_be_switched_off(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    server["local_ai_fallback"] = False
    with pytest.raises(R.NoProviderError):
        R.chat([{"role": "user", "content": "hello"}])


def test_local_first_when_the_owner_puts_it_first(server, monkeypatch):
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    monkeypatch.setattr(R, "available", lambda: ["openai"])
    monkeypatch.setattr(R.cfg, "get_brain_priority", lambda: ["local", "openai"])
    assert R.chat_order() == ["local", "openai"]
    assert R.provider_order() == ["openai"]                  # other callers (the council) never get it


def test_no_server_means_no_local_provider(monkeypatch):
    monkeypatch.setattr(L.cfg, "get_pref", lambda k, d=None: {"local_ai_url": "http://127.0.0.1:9/v1"}.get(k, d))
    L.reset()
    assert L.discover(force=True) == [] and not L.available()
