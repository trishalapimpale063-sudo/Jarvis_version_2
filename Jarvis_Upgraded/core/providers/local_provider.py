"""
core/providers/local_provider.py — AI models running on this PC (Ollama, LM Studio, llama.cpp, vLLM, Jan, or any
OpenAI-compatible server) as a normal chat brain for core/llm_router.

  * local_only mode: this is the brain, instead of refusing every typed question.
  * cloud mode: tried last, so JARVIS still answers when the internet or every key is down
    ("local_ai_fallback": false turns that off; put "local" in "brain_priority" to use it first).

Settings (config/api_keys.json), all optional:
  "local_ai_url"       one server, e.g. "http://127.0.0.1:1234/v1". Default: look for the usual servers below.
  "local_ai_model"     model name to use. Default: the best chat model the server lists.
  "local_ai_fallback"  true (default) / false.

In local_only mode only addresses core/egress.py allows are used: Ollama (127.0.0.1:11434) by default. Another local
server needs its address in "local_only_allow" (e.g. "127.0.0.1:1234"), because a local port can also be a proxy that
forwards to the internet (engineering/DECISIONS.md ADR-009).

Server list and model discovery adapted from OpenJarvis (https://github.com/open-jarvis/OpenJarvis),
src/openjarvis/engine/openai_compat_engines.py, ollama.py and _discovery.py, Apache License 2.0
(see THIRD_PARTY_NOTICES.md). Changes for JARVIS: no engine registry; parallel short probes with a 30-second cache;
egress-aware discovery; a chat-model ranking that skips embedding and vision-only models.
"""
from __future__ import annotations

import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import urlparse

import requests

from memory import config_manager as cfg

KNOWN_SERVERS = (                       # (name, OpenAI-compatible base URL)
    ("ollama", "http://127.0.0.1:11434/v1"),
    ("lmstudio", "http://127.0.0.1:1234/v1"),
    ("llamacpp", "http://127.0.0.1:8080/v1"),
    ("vllm", "http://127.0.0.1:8000/v1"),
    ("jan", "http://127.0.0.1:1337/v1"),
)
PROBE_TIMEOUT = 0.6
CACHE_SECONDS = 30.0
NOT_CHAT = re.compile(r"embed|bge-|nomic|e5-|minilm|rerank|whisper|tts|clip|moondream", re.I)
# Families that follow instructions and call tools well, best first (used only when "local_ai_model" is not set).
_PREFERRED = ("qwen3", "qwen2.5", "llama3.3", "llama3.2", "llama3.1", "gemma3", "mistral-small", "mistral-nemo",
              "mistral", "phi4", "deepseek-r1", "granite", "llama3", "gemma2", "phi3")
_VISION = re.compile(r"llava|vision|-vl|vl-|gemma3|minicpm-v|bakllava|qwen2\.5vl", re.I)


@dataclass
class Server:
    name: str
    base: str
    models: list[str] = field(default_factory=list)


_lock = threading.Lock()
_cache: tuple[float, list[Server]] | None = None
_starting = threading.Lock()
_ollama: tuple[float, Server] | None = None
OLLAMA = KNOWN_SERVERS[0][1]


def _client():
    # A system HTTP proxy must never receive a loopback prompt.
    client = requests.Session()
    client.trust_env = False
    return client


def _pref(name, default=None):
    try:
        return cfg.get_pref(name, default)
    except Exception:
        return default


def _allowed(base: str) -> bool:
    """In local_only mode, only addresses the egress contract allows; in cloud mode, any address."""
    try:
        from core import egress
        if not egress.blocks_cloud():
            return True
        u = urlparse(base)
        return egress.allowed_destination(u.hostname or "", u.port or (443 if u.scheme == "https" else 80))
    except Exception:
        return False


def candidates() -> list[tuple[str, str]]:
    url = str(_pref("local_ai_url", "") or "").strip().rstrip("/")
    if url:
        if not re.search(r"/v\d+$", url):
            url += "/v1"
        return [("custom", url)]
    if os.environ.get("JARVIS_LOCAL_AI_DISCOVERY") == "0":      # tests: never pick up a server running on this PC
        return []
    return list(KNOWN_SERVERS)


def _probe(name: str, base: str) -> Server | None:
    try:
        if base == OLLAMA:
            return _installed(2.)
        with _client() as client:
            r = client.get(base + "/models", timeout=(PROBE_TIMEOUT, 2.0), allow_redirects=False)
        if r.status_code != 200:
            return None
        items = (r.json() or {}).get("data") or []
        models = sorted({str(m.get("id")) for m in items if isinstance(m, dict) and m.get("id")})
        return Server(name, base, models) if models else None
    except (requests.RequestException, ValueError):
        return None


def _installed(timeout):
    """Only locally stored models. Ollama also lists remote aliases in /v1/models."""
    with _client() as client:
        response = client.get(OLLAMA[:-3] + "/api/tags", timeout=(min(.5, timeout), timeout), allow_redirects=False)
        response.raise_for_status()
        rows = response.json().get("models", [])
    models = [row["name"] for row in rows if isinstance(row, dict) and isinstance(row.get("name"), str)
              and row["name"] and not row.get("remote_model") and not row.get("remote_host")
              and "cloud" not in row["name"].casefold()]
    return Server("ollama", OLLAMA, models) if models else None


def enabled():
    return bool(_pref("local_ai_fallback", True)) or "local" in cfg.get_brain_priority()


def prepare(timeout=45., cancel=None):
    """On an actual local turn, wait for the HTTP catalog, not just an open socket."""
    global _ollama
    from core import offline
    if timeout <= 0 or not any(b == OLLAMA for _, b in candidates()) or not _allowed(OLLAMA):
        return
    end = time.monotonic() + timeout
    if not _starting.acquire(timeout=timeout):
        return
    try:
        if _ollama and time.monotonic() < _ollama[0] and offline.listening():
            return
        _ollama = None
        if not offline.start(min(8., end - time.monotonic()), cancel):
            return
        while time.monotonic() < end and not (cancel and cancel.is_set()):
            try:
                server = _installed(min(2., max(.01, end - time.monotonic())))
                if server:
                    _ollama = (time.monotonic() + CACHE_SECONDS, server)
                return
            except requests.Timeout:
                continue
            except (requests.RequestException, ValueError, AttributeError, TypeError):
                return
    finally:
        _starting.release()


def prepare_desktop():
    """Run off the UI thread when connectivity is lost. Preload with no chat or user data."""
    from core import egress
    if not (egress.blocks_cloud() or enabled()):
        return ""
    prepare()
    models = chat_models()
    if not models:
        return ""
    server, _, name = models[0].partition("::")
    if server == "ollama":
        try:
            with _client() as client:
                response = client.post(OLLAMA[:-3] + "/api/generate", json={"model": name, "stream": False,
                                      "keep_alive": "5m"}, timeout=(.6, 40), allow_redirects=False)
                if response.status_code != 200:
                    return ""
        except requests.RequestException:
            return ""
    return models[0]


def discover(force: bool = False) -> list[Server]:
    """Running local servers that list at least one model. Cached for CACHE_SECONDS; never raises."""
    global _cache
    ready = _ollama
    if (not force and ready and time.monotonic() < ready[0] and _allowed(OLLAMA)
            and any(b == OLLAMA for _, b in candidates()) and chat_models(ready[1])):
        return [ready[1]]
    with _lock:
        if not force and _cache and time.monotonic() - _cache[0] < CACHE_SECONDS:
            return list(_cache[1])
    todo = [(n, b) for n, b in candidates() if _allowed(b)]
    found: list[Server] = []
    if todo:
        with ThreadPoolExecutor(max_workers=len(todo)) as ex:
            for s in ex.map(lambda nb: _probe(*nb), todo):
                if s is not None:
                    found.append(s)
    with _lock:
        _cache = (time.monotonic(), found)
    return list(found)


def reset() -> None:
    global _cache, _ollama
    with _lock:
        _cache = None
        _ollama = None


def _rank(model: str) -> tuple:
    m = model.lower()
    fam = next((i for i, f in enumerate(_PREFERRED) if f in m), len(_PREFERRED))
    size = re.search(r"(\d+(?:\.\d+)?)b\b", m)
    b = float(size.group(1)) if size else 7.0
    # A compact instruction model is a better interactive default than a 32B
    # model on this 16 GB laptop. An explicit owner choice still has priority.
    # Keep the locally installed Freefall vision model available for images
    # without loading its image encoder for ordinary offline conversations.
    return (b > 8, bool(re.search(r"-vl\b", m)), fam, b > 5, -min(b, 8.0), m)


def chat_models(server: Server | None = None) -> list[str]:
    servers = [server] if server else discover()
    chosen = str(_pref("local_ai_model", "") or "").strip()
    out: list[str] = []
    for s in servers:
        names = [m for m in s.models if not NOT_CHAT.search(m) and "cloud" not in m.casefold()]
        if chosen and chosen in names:
            names = [chosen] + [m for m in names if m != chosen]
        else:
            names.sort(key=_rank)
        out += [f"{s.name}::{m}" for m in names]
    return out


def available() -> bool:
    return bool(chat_models())


def supports(model: str, tools: bool, vision: bool) -> bool:
    name = model.split("::", 1)[-1]
    if NOT_CHAT.search(name):
        return False
    return not vision or bool(_VISION.search(name))


def _server_for(model: str) -> tuple[str, str]:
    server, _, name = model.partition("::")
    for s in discover():
        if s.name == server and name in s.models and "cloud" not in name.casefold() and _allowed(s.base):
            return s.base, name
    raise LookupError(server)


def chat(model, messages, tools, stream_cb, tier, hard, cancel, timeout):
    """One turn on a local model, through llm_router's OpenAI-compatible stream and tool-call parsing."""
    from core import llm_router as R
    try:
        base, name = _server_for(model)
    except LookupError:
        reset()
        raise R.LLMError(f"local AI server for {model} stopped", "network", provider="local")
    stream = stream_cb is not None
    body = {"model": name, "messages": R._to_openai_messages(messages), "stream": stream}
    if base == OLLAMA:
        # Keep short factual responses more consistent on small CPU models.
        body["temperature"] = .15
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    deadline = time.monotonic() + timeout
    for _attempt in range(2):
        if cancel is not None and cancel.is_set():
            raise R.LLMError("cancelled", "cancelled", provider="local")
        remaining = R._remaining(deadline - time.monotonic())
        try:
            with _client() as client:
                r = client.post(base + "/chat/completions", json=body, stream=stream, allow_redirects=False,
                                timeout=(min(R.CONNECT_TIMEOUT, remaining), remaining))
        except (requests.ConnectionError, requests.Timeout) as e:
            reset()
            raise R.LLMError(f"local AI ({name}): not reachable ({type(e).__name__})", "network", provider="local")
        if r.status_code == 200:
            try:
                return R._consume_stream(r, stream_cb, cancel) if stream else R._parse_full(r.json())
            except R.LLMError:
                raise
            except (requests.RequestException, ValueError) as e:
                raise R.LLMError(f"local AI: stream interrupted ({type(e).__name__})", "network", provider="local")
            finally:
                r.close()
        err = R._err_text(r)
        r.close()
        if r.status_code == 400 and tools and "tool" in err.lower() and "tools" in body:
            body.pop("tools", None)               # an older model that cannot call tools still answers in words
            body.pop("tool_choice", None)
            continue
        kind, status = R._classify(r.status_code, err)
        raise R.LLMError(f"local AI {r.status_code}: {err}", kind, status, "local")
    raise R.LLMError("local AI: request kept failing", "bad_request", provider="local")


def setup_hint() -> str:
    return "I couldn't reach a local chat model. Check that Ollama has a downloaded chat model and try again."
