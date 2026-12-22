"""
core/api_server.py — an OpenAI-compatible endpoint on this PC, so other apps (VS Code extensions, Open WebUI, scripts)
can use JARVIS's text brain: your keys, your provider order, your local models, your local-only setting.

Off by default. Turn on with "api_server_enabled": true in config/api_keys.json (port: "api_server_port", default 8765).
The token is created on first start and saved as "api_server_token"; clients send "Authorization: Bearer <token>".

    GET  /v1/models              jarvis, jarvis-smart
    POST /v1/chat/completions    messages in, answer out (stream: true supported)
    GET  /health

Safety:
  * listens on 127.0.0.1 only, and refuses requests whose Host header is not this PC (stops DNS-rebinding pages);
  * the token is compared in constant time; bodies over 2 MB are refused;
  * chat only: client-supplied "tools" are ignored and JARVIS's own tools are never run from here, so another program
    cannot use this door to touch files, send messages or drive the desktop.

Endpoint shape follows OpenJarvis's OpenAI-compatible server (https://github.com/open-jarvis/OpenJarvis),
src/openjarvis/server/, Apache License 2.0 (see THIRD_PARTY_NOTICES.md); written for JARVIS on the standard library.
"""
from __future__ import annotations

import hmac
import json
import secrets as _secrets
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 2 * 1024 * 1024
MODELS = {"jarvis": "fast", "jarvis-smart": "smart"}
_ALLOWED_ROLES = {"system", "user", "assistant"}


def _pref(name, default=None):
    try:
        from memory.config_manager import get_pref
        return get_pref(name, default)
    except Exception:
        return default


def token(create: bool = True) -> str:
    t = str(_pref("api_server_token", "") or "")
    if not t and create:
        t = "jv-" + _secrets.token_urlsafe(32)
        from memory.config_manager import save_pref
        save_pref("api_server_token", t)
    return t


def _messages(raw) -> list[dict]:
    out = []
    for m in raw if isinstance(raw, list) else []:
        if not isinstance(m, dict) or m.get("role") not in _ALLOWED_ROLES:
            continue
        c = m.get("content")
        if isinstance(c, list):                                  # [{"type":"text","text":...}, ...]
            c = "\n".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
        if isinstance(c, str) and c.strip():
            out.append({"role": m["role"], "content": c})
    return out


def make_handler(tok: str, port_ref: list, chat_fn=None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "JARVIS-API/1.0"

        def log_message(self, *a):
            pass

        def _send(self, code: int, obj: dict) -> None:
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _error(self, code: int, message: str, kind: str = "invalid_request_error") -> None:
            self._send(code, {"error": {"message": message, "type": kind}})

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").lower()
            return host in {f"127.0.0.1:{port_ref[0]}", f"localhost:{port_ref[0]}", f"[::1]:{port_ref[0]}"}

        def _auth_ok(self) -> bool:
            got = self.headers.get("Authorization") or ""
            want = f"Bearer {tok}"
            return hmac.compare_digest(got.encode(), want.encode())

        def _guard(self) -> bool:
            if not self._host_ok():
                self._error(403, "This server only answers requests addressed to this computer.", "forbidden")
                return False
            if self.path.startswith("/health"):
                return True
            if not self._auth_ok():
                self._error(401, "Missing or wrong token (Settings: api_server_token).", "authentication_error")
                return False
            return True

        def do_GET(self):
            if not self._guard():
                return
            if self.path.startswith("/health"):
                return self._send(200, {"status": "ok"})
            if self.path.rstrip("/") == "/v1/models":
                return self._send(200, {"object": "list", "data": [{"id": m, "object": "model", "owned_by": "jarvis"}
                                                                   for m in MODELS]})
            self._error(404, "Not found")

        def do_POST(self):
            if not self._guard():
                return
            if self.path.rstrip("/") != "/v1/chat/completions":
                return self._error(404, "Not found")
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n <= 0 or n > MAX_BODY:
                return self._error(413 if n > MAX_BODY else 400, "Body missing or larger than 2 MB.")
            try:
                body = json.loads(self.rfile.read(n))
            except ValueError:
                return self._error(400, "Body is not JSON.")
            msgs = _messages(body.get("messages"))
            if not msgs or msgs[-1]["role"] != "user":
                return self._error(400, "messages must end with a user message.")
            model = str(body.get("model") or "jarvis")
            tier = MODELS.get(model, "fast")
            from core import llm_router
            chat = chat_fn or llm_router.chat
            cid, created = "chatcmpl-" + uuid.uuid4().hex[:12], int(time.time())
            if body.get("stream"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()

                def emit(delta: dict, finish=None):
                    chunk = {"id": cid, "object": "chat.completion.chunk", "created": created, "model": model,
                             "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                    self.wfile.flush()

                def on_text(piece: str):
                    if piece and piece != llm_router.RESET:
                        emit({"content": piece})
                emit({"role": "assistant"})
                try:
                    chat(msgs, tier=tier, stream_cb=on_text, task="chat")
                    emit({}, "stop")
                except Exception as e:
                    emit({"content": f"\n[JARVIS could not answer: {e}]"}, "stop")
                self.wfile.write(b"data: [DONE]\n\n")
                return
            try:
                res = chat(msgs, tier=tier, task="chat")
            except Exception as e:
                kind = getattr(e, "kind", "server_error")
                return self._error(503 if kind in ("auth", "local_only", "network", "quota") else 500, str(e), str(kind))
            self._send(200, {"id": cid, "object": "chat.completion", "created": created, "model": model,
                             "choices": [{"index": 0, "message": {"role": "assistant", "content": res.text or ""},
                                          "finish_reason": "stop"}],
                             "jarvis": {"provider": getattr(res, "provider", ""), "model": getattr(res, "model", "")}})
    return Handler


class ApiServer:
    def __init__(self, port: int = 0, tok: str | None = None, chat_fn=None):
        self.tok = tok or token()
        self._port = [port]
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(self.tok, self._port, chat_fn))
        self._port[0] = self.httpd.server_address[1]
        self.thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return self._port[0]

    def start(self) -> "ApiServer":
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="jarvis-api", daemon=True)
        self.thread.start()
        return self

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def start_if_enabled() -> ApiServer | None:
    if not bool(_pref("api_server_enabled", False)):
        return None
    try:
        port = int(_pref("api_server_port", 8765))
        srv = ApiServer(port=port).start()
        print(f"[API] OpenAI-compatible server on http://127.0.0.1:{srv.port}/v1 (token in Settings: api_server_token)")
        return srv
    except OSError as e:
        print(f"[API] not started: {e}")
        return None
