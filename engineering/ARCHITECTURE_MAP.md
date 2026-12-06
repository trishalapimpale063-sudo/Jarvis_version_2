# Architecture map (repository audit)

This also serves as `REPOSITORY_AUDIT.md`. The request-to-result path of the desktop is described in
`../ARCHITECTURE.md` (written in the earlier engineering-upgrade session and re-checked against the source today). This
file adds what that document does not cover: layout, entry points, repository structure, graph evidence, and the
OpenJarvis structure used for comparison.

## Repositories and layout

| Path | What it is | Git |
|---|---|---|
| `D:\JARVIS_ECOSYSTEM` | Primary product (JARVIS V2) | Outer repo → `Jarvis_version_2`. Its `.git/info/exclude` lists `/Jarvis_Upgraded/`, so new desktop files must be force-added. |
| `Jarvis_Upgraded/` | Desktop application (PyQt6, voice, desktop control, PRIME host) | **Also** its own repo → `Jarvis_version_01`. Both repos track the same files (see RISKS R-05). |
| `Agents/{ALTAS,ATHENA,CHRONOS,FORGE,MUSE,NEXUS,ORACLE,QUANTUM,SENTINEL,TITAN}` | Ten specialist packages; ATLAS lives in the folder `ALTAS` | Tracked by the outer repo. `NEXUS` and `QUANTUM` also contain nested `.git` folders. |
| `engineering/` | Persistent engineering state (this folder) | Outer repo |
| `engineering-evidence/`, `ARCHITECTURE.md`, `BASELINE_AUDIT.md`, `SECURITY_REVIEW.md`, `ENGINEERING_UPGRADE_PLAN.md` | Earlier engineering-upgrade session | Outer repo |
| `D:\JARVIS_REFERENCE\OpenJarvis` | Reference only, read, never executed | Shallow clone, git hooks disabled |
| `D:\JARVIS_RELEASE` | Packaging pipeline and reports (outside both repos) | none |

## Entry points

| Entry | Path | Notes |
|---|---|---|
| Desktop GUI | `Jarvis_Upgraded/main.py` (desktop shortcut runs `pythonw main.py`) | Single-instance mutex, PyQt window, `JarvisLive` voice supervisor. **Starts the phone dashboard unconditionally** (`main.py:3280-3288`). |
| PRIME diagnostics CLI | `python -m core.prime.cli {list,health,route,ask}` | Specialist discovery, health and runs; `--local-model`, `--auto-local`, `--mock-reply` |
| Specialist workers | `core/prime/worker.py` → `Agents/<X>/<pkg>` | Fresh Python `-I -S` per activation, per-agent `.venv`, Windows Job object, protocol 1.0 frames |
| Specialist CLIs | `python -m <agent>` inside each `Agents/<X>` | Used by each agent's own tests |
| Tests | `Jarvis_Upgraded/tools/run_tests.py` | Copies the tree to an isolated workspace and uses `.test-deps`; pytest is not declared in any requirements file |
| Phone dashboard | `dashboard/server.py` (FastAPI and uvicorn on `0.0.0.0:8000`, TLS `:8001`) | See FEATURE_PARITY_MATRIX row "Local API / phone dashboard" |
| JARVIS Anywhere | `anywhere/` | Private remote access over Tailscale |

## Size (Python lines, excluding tests, `.test-deps` and `backups/`)

`core` 15,276 · `core/prime` 2,392 · `core/providers` 361 · `actions` 14,347 · `ultimate` 2,944 · `anywhere` 1,643 ·
`memory` 1,222 · `dashboard` 643 · `plugins` 303 · `tools` 3,544 · `ui.py` about 6,770 · `main.py` (the largest
single module). `tests`: 42 files, 14,464 lines.

## Graph evidence (Graphify 0.9.122, AST extraction, no model calls)

| Graph | Nodes | Edges | Communities | Most connected nodes |
|---|---:|---:|---:|---|
| `Jarvis_Upgraded/graphify-out` | 6,499 | 17,100 | 197 | `JarvisLive` 108, `MainWindow` 93, `GestureEngine` 68, `invoke()` 63, `Skill` 61, `TaskExecutionEngine` 56, `IntegrationRegistry` 53, `ToolResult` 52, `Brain` 51 |
| `OpenJarvis/src/graphify-out` | 12,949 | 31,306 | 462 | `EvalRecord` 386, `ToolResult` 260, `ToolSpec` 243, `EventBus` 242, `Message` 229, `BaseTool` 177, `load_config()` 141 |

**What the graphs show, checked against the source:**

- **JARVIS concentrates on two god objects.** `JarvisLive` (`main.py`) and `MainWindow` (`ui.py`) hold most runtime
  wiring. Many live-session tools are implemented directly in `main.py` (also noted in `../ARCHITECTURE.md`). This is
  the main maintainability risk and the reason changes are kept narrow.
- **OpenJarvis concentrates on contracts.** Its hubs are typed records (`EvalRecord`, `ToolSpec`, `Message`) and a
  shared `EventBus`, with registries for engines, routers and tools. That is the shape to borrow for JARVIS's
  capability registry and evaluation work, adapted to JARVIS's existing modules rather than copied.
- The graphs show *structure*, not runtime behaviour. Every conclusion used in a decision was confirmed in the source
  file it names.

## OpenJarvis structure (`src/openjarvis`, 691 Python files)

| Area | Files / lines | Notes |
|---|---|---|
| `engine/` | 18 / 5,802 | `InferenceEngine` ABC (`generate`, `stream`, `list_models`, `health`, `can_serve`, `prepare`). Engines: ollama, cloud, litellm, nim, gemma_cpp, Apple FM, plus vllm, sglang, llamacpp, mlx, lmstudio and exo via `openai_compat_engines.py` |
| `intelligence/` | 2 / 1,250 | `model_catalog.py` with 78 `ModelSpec` entries |
| `learning/` | 81 / 14,521 | Routing (complexity, heuristic, learned), optimisers (DSPy, GEPA, ACE), spec search, SFT/GRPO/LoRA |
| `evals/` | 147 / 37,366 | 38 dataset adapters, scorers, trackers, comparison |
| `agents/` | 54 / 24,335 | ReAct, deep research, Claude Code and OpenHands runners, hybrid |
| `tools/` | 58 / 14,612 | Including `storage/` (sqlite, bm25, dense, faiss, hybrid, colbert, knowledge graph) |
| `security/` | 20 / 5,017 | Capabilities (RBAC), boundary scanners, injection, SSRF, Ed25519 signing, audit hash chain, taint |
| `telemetry/` | 19 / 4,293 | Energy (NVIDIA, AMD, Apple, RAPL), FLOPs, tokens/s, phase metrics |
| `server/` | 27 / 12,074 | FastAPI with auth middleware |
| `channels/` | 29 channels | Telegram, Slack, Signal and others |
| `rust/crates` | 17 crates | Rust ports of core subsystems |
| CI | `.github/workflows` (14) | ci, security-sast, desktop, docker-validation and others |

## Interfaces in JARVIS today (for Phase 1–3 consolidation)

| Interface | Where it lives now | Observation |
|---|---|---|
| Model access | `core/llm_router.py` (desktop) and `core/prime/gateway.py` (specialists) | Two paths; only PRIME can reach Ollama |
| Tool execution | `core/tool_bus.py`, `tool_runtime.py`, `tool_schema.py`, plus inline tools in `main.py` | Validation at dispatch already exists |
| Permissions | `core/permissions.py`, `confirm.py`, `operation_guard.py` | Checked at dispatch; remote-origin commands are not distinguished |
| Orchestration | `core/orchestrator.py` and `task_engine.py` (desktop side effects); `core/prime/runtime.py` (analytical workers); `prime/projects.py` (staged projects) | Two engines with distinct, documented roles; not duplicates |
| Memory | `memory/*` | One store family; lexical retrieval |
| Evidence | `tool_result.py`, `process_result.py`, `edit_transaction.py`, `prime/artifacts.py` | Several evidence types, no shared outcome enum |
