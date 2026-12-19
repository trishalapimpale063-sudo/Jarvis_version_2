# Third-party notices

## Freefall

The [Windows session worker](Jarvis_Upgraded/tools/freefall_worker.py) imports the [Freefall](https://github.com/walidboulanouar/freefall) 0.3.0 Python package from the local clone’s virtual environment. It uses the Freefall planner loop, command parser, input monitor, local safety gate, speech pipeline, frame ring and task store. The Qt interface and window-specific Windows UI Automation executor are part of JARVIS. Models are separate local downloads. Freefall's installer verified the pinned Whisper Small files. Ollama verified the Qwen3-VL 2B manifest and blobs.

[`Jarvis_Upgraded/core/freefall_tasks.py`](Jarvis_Upgraded/core/freefall_tasks.py) is the unmodified SQLite task store from [Freefall 0.3.0](https://github.com/walidboulanouar/freefall/blob/8fc22dd0255aebf05d1aa777dd2920ebdcdd472a/src/freefall/tasks/__init__.py), commit `8fc22dd0255aebf05d1aa777dd2920ebdcdd472a`. Copyright (c) 2026 Freefall contributors. The [MIT license](third_party/Freefall/LICENSE) accompanies this copy. JARVIS uses this module for sequencing desktop requests and keeping unfinished research topics. The [installation check](engineering-evidence/freefall-install.json) compares the module in the clone, installed wheel and JARVIS.

[`Jarvis_Upgraded/ultimate/instant.py`](Jarvis_Upgraded/ultimate/instant.py) adapts the navigation and follow-up grammar from [Freefall](https://github.com/walidboulanouar/freefall/blob/main/src/freefall/instant.py), version 0.2.0, source blob `9ec21e49f716bcfa226ece0578b91b245d180d7c`. Copyright (c) 2026 Freefall contributors. The adapted grammar retains the [MIT license](third_party/Freefall/LICENSE). JARVIS uses window-scoped Windows UI Automation, relative scroll distances, individual approvals and local result checks. The Freefall server, screen stream, executable and provider packages are not bundled.

## OpenJarvis

Parts of JARVIS are adapted from **OpenJarvis** (https://github.com/open-jarvis/OpenJarvis), commit `a5d7e75`
(10 December 2026), Copyright the OpenJarvis authors, licensed under the **Apache License, Version 2.0**. A copy of that
licence is in [`third_party/OpenJarvis/LICENSE`](third_party/OpenJarvis/LICENSE).

The adapted code stays under the Apache License 2.0. Each adapted file says at the top which OpenJarvis file it comes
from and what was changed. No OpenJarvis file was copied unchanged: every one was rewritten to fit JARVIS's tool
runtime, settings file, Windows setup and code style.

| JARVIS file | Adapted from (OpenJarvis `src/openjarvis/...`) | Main changes |
| --- | --- | --- |
| `Jarvis_Upgraded/core/safety/file_policy.py` | `security/file_policy.py` | Protected folders as well as file names; Windows credential stores; allowed-folders setting |
| `Jarvis_Upgraded/core/safety/injection.py` | `security/injection_scanner.py` | More phrasings; plain-language banner for the model |
| `Jarvis_Upgraded/core/safety/redaction.py` | `security/credential_stripper.py`, `security/taint.py` | More providers, PEM blocks, `password = ...` assignments |
| `Jarvis_Upgraded/core/safety/ssrf.py` | `security/ssrf.py` | No DNS lookups; local addresses ask instead of refusing; `file://` goes to the file policy |
| `Jarvis_Upgraded/core/safety/turn.py` | `security/taint.py` (idea) | Turn-level taint tied to the user's own words |
| `Jarvis_Upgraded/core/providers/local_provider.py` | `engine/openai_compat_engines.py`, `engine/ollama.py`, `engine/_discovery.py` | One provider for every local server; egress-aware discovery; chat-model ranking |
| `Jarvis_Upgraded/core/knowledge/chunker.py` | `connectors/chunker.py` | Documents only; Markdown headings kept per passage; smaller passages |
| `Jarvis_Upgraded/core/knowledge/store.py` | `connectors/store.py`, `connectors/hybrid_search.py` | Local files only; per-folder roots; BM25 + vector Reciprocal Rank Fusion in one SQLite file |
| `Jarvis_Upgraded/core/knowledge/embedder.py` | `connectors/embeddings.py` | Local OpenAI-compatible `/embeddings`; model found by discovery |
| `Jarvis_Upgraded/core/routines/__init__.py`, `schedule.py` | `scheduler/scheduler.py`, `scheduler/store.py` | Natural-language schedules; built-in cron; runs checked like typed requests |
| `Jarvis_Upgraded/core/api_server.py` | `server/` (endpoint shape) | Standard library; loopback and Host checks; chat only |
| `Jarvis_Upgraded/core/traces.py` | `traces/store.py`, `traces/analyzer.py` | JSONL; metadata only, no queries or messages |
