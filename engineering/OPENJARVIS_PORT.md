# Features ported from OpenJarvis (10 Dec 2026)

Branch `feature/openjarvis-port`, built on `feature/llm-council`. Four OpenJarvis capabilities that JARVIS lacked
(rows marked MISSING or PARTIAL in `FEATURE_PARITY_MATRIX.md`) were adapted into JARVIS's own architecture. Credits and
licence: `THIRD_PARTY_NOTICES.md`.

| Feature | What you can say or do | Where |
| --- | --- | --- |
| Safety layer | Nothing to do: it is always on | `core/safety/`, wired into `core/tool_runtime.invoke` |
| Local AI chat | Run Ollama / LM Studio / llama.cpp / vLLM / Jan; JARVIS uses it | `core/providers/local_provider.py`, `core/llm_router.py` |
| Document memory | "Index my Documents folder", "what do my chemistry notes say about carbocations?" | `core/knowledge/`, `actions/knowledge_base.py` |
| Routines | "Every weekday at 8am, summarise my unread email", "list my routines", "pause the news one" | `core/routines/`, `actions/routines.py` |
| API server | Point an OpenAI-compatible app at `http://127.0.0.1:8765/v1` | `core/api_server.py` |
| Traces | "How are my AI models doing today?" or `python tools/traces_report.py` | `core/traces.py`, `actions/ai_usage.py` |

## 1. Safety layer

Every tool call (voice, typed chat, task engine, connectors) now passes these checks:

| Situation | What JARVIS does |
| --- | --- |
| A tool would read or change `~/.ssh`, `~/.aws`, browser profiles, Windows credential stores, `.env`, `*.pem`, `id_rsa`, `api_keys.json` and similar | Refuses. If you named the exact file yourself, it asks first |
| A path is outside your allowed folders (when set) | Refuses |
| Delete, move, rename or overwrite of something you did not name this turn | Asks (even with confirmation cards switched off). "Clean my downloads folder" covers files in Downloads |
| More than 5 files in one call | Asks |
| A file, page, email or screen contained text giving orders to the AI | Labels that text as data for the model, and asks before any change for the rest of that request |
| Tool output contains keys, tokens, private keys or `password = …` | Removes them before the model sees them |
| Cloud metadata address (169.254.169.254 …) | Refuses. Local-network addresses you did not name ask first |

Learned desktop skills replay as trusted (you demonstrated them), but protected files are still refused.

Settings (`config/api_keys.json`):

```json
"safety_allowed_folders": ["C:\\Users\\you\\Documents", "D:\\Projects"],
"safety_bulk_threshold": 5
```

## 2. Local AI chat

* **Local-only mode:** typed questions are answered by the local model instead of refused.
* **Cloud mode:** the local model is the last fallback when every key fails or the internet is down.

Quick start: install Ollama, then `ollama pull qwen2.5:7b` (and `ollama pull nomic-embed-text` for document search by
meaning).

```json
"local_ai_url": "http://127.0.0.1:1234/v1",     // optional: one server (LM Studio here); default = auto-detect
"local_ai_model": "qwen2.5:7b",                  // optional: default = best chat model the server lists
"local_ai_fallback": true,                       // cloud mode: use it when the cloud fails
"brain_priority": ["local", "openai"]            // optional: local first
```

In local-only mode only Ollama's port is allowed by default (ADR-009). For LM Studio add `"local_only_allow":
["127.0.0.1:1234"]`.

## 3. Document memory

`knowledge_base` indexes a folder into `memory/knowledge.db` (git-ignored). Re-indexing reads only new or changed
files and drops deleted ones.

* **Indexed:** text, Markdown, code, CSV, HTML and notebooks. PDF and Word too when `pypdf` / `python-docx` are
  installed.
* **Never indexed:** protected files, and hidden, `.git`, `node_modules` and virtual-environment folders.
* **Search:** by words (BM25) always. Also by meaning when a local embedding model runs; the two rankings are fused.
* **Privacy:** documents and vectors never leave the PC. Answers quote the passage and name the file.

## 4. Routines

A routine is your own request saved with a schedule. When due, it is answered exactly as if you typed it: same brain,
same tools, same safety checks. Its saved words count as yours for that run.

* **Schedules:** "every weekday at 8am", "daily 21:00", "every Monday at 9", "mondays and thursdays at 18:00",
  "weekends at 10", "every 2 hours", "tomorrow at 9", "once 2026-12-24 09:00", or a 5-field cron expression.
* **If the PC was off:** a missed run runs once when JARVIS is back, never several times in a row.
* **Limits:** at most 50 routines, at most one run at a time, at most every 5 minutes.

Windows reminders (`reminder`, `manage_schedule`) are unchanged.

## 5. OpenAI-compatible API server

Off by default. Turn it on with `"api_server_enabled": true` (port `"api_server_port"`, default 8765). The token is
created on first start as `"api_server_token"`.

```
curl http://127.0.0.1:8765/v1/chat/completions -H "Authorization: Bearer <token>" \
     -H "Content-Type: application/json" -d '{"model":"jarvis","messages":[{"role":"user","content":"hi"}]}'
```

* **Models:** `jarvis` (fast) and `jarvis-smart`.
* **Chat only:** client tools are ignored, and JARVIS's own tools never run from here.
* **Access:** listens on 127.0.0.1 only, and refuses requests whose Host header is not this PC.

## 6. Traces

Every model call adds one line to `memory/traces.jsonl` (git-ignored, rotated at 5 MB): provider, model, task,
seconds, outcome and error kind. It stores no question, answer or key. `ai_usage` and `tools/traces_report.py`
summarise it: calls, failures, typical and slowest-5% times per model.

## Tests

| File | Tests | Covers |
| --- | --- | --- |
| `tests/test_safety_layer.py` | 52 | The four attacks from the comparison report, plus normal requests that must not ask |
| `tests/test_local_ai_chat.py` | 11 | An in-process OpenAI-compatible fake server, including tool calls and streaming |
| `tests/test_knowledge_base.py` | 12 | A fake local embedding server for search by meaning |
| `tests/test_routines_api_traces.py` | 25 | Simulated time and a real loopback API server |

No test needs the network, a key or a real model.
