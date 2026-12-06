# Feature parity matrix — JARVIS V2 vs OpenJarvis

Phase 0, 5 Dec 2026. **JARVIS** = outer repo `23594f8` (branch `v3/phase0-audit`), desktop repo `9095622`.
**OpenJarvis (OJ)** = `bffb8bbc1cfc7496887df7485c36c2f089e22411`, shallow clone at `D:\JARVIS_REFERENCE\OpenJarvis`.

How to read this:
- **Status** is JARVIS's status, using the directive's classes (VERIFIED, IMPLEMENTED, PARTIAL, MISSING, BROKEN,
  BLOCKED, EQUIVALENT, SUPERIOR).
- **OpenJarvis was read, not run.** Running its tests needs its dependencies installed (about 25 packages, including
  `datasets`, `openai` and `posthog`), and dependency installation was not authorised. Every OJ cell is therefore source
  evidence only. No row claims JARVIS is better or worse at *runtime* than OJ.
- **"J-only"** means OJ has no comparable implementation in source. It is not a measured superiority claim, so no row
  uses SUPERIOR.
- **Runtime evidence** refers to `engineering/evidence/baseline/` (desktop suite 1,305 passed / 1 skipped; specialist
  suites; `prime-health.json`; fingerprints), unless a row says otherwise.
- **Priority:** P0 = Phase 1 blocker, P1 = Phase 1–2, P2 = Phase 3–4, P3 = later or optional.
- **Complexity:** S < 1 day, M = 1–3 days, L > 3 days.

## A. Inference and models

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cloud providers | `engine/cloud.py`, `litellm.py` | `core/providers/{gemini,openai,deepseek,anthropic}_provider.py`, `core/llm_router.py` | Four provider modules; router with capability filtering and cooldowns | Mocked provider tests pass. No live calls (not authorised). The `anthropic` package is not installed, so that provider is untested. | IMPLEMENTED | Live behaviour unverified | Separate live-provider job, opt-in, with a budget | S | User API keys and approval | Keys sent only to their own provider | P2 | Live contract test per provider passes under an explicit flag |
| OpenAI-compatible gateway | `engine/_openai_compat.py` | `core/omniroute.py`, `core/prime/gateway.py:OmniGateway` | HTTPS-or-loopback check, `json_schema` output, error mapping | `test_prime*` pass (mocked) | IMPLEMENTED | Covers OmniRoute only | Generalise to any loopback or approved endpoint (covers the next row) | M | None | Endpoint allow-list | P1 | Same contract tests against a fake OpenAI-compatible server |
| Ollama | `engine/ollama.py` | `core/prime/gateway.py:LocalGateway`, `AutoLocalGateway` | Loopback 11434, `trust_env=False`, capability probe via `/api/show` | **WP-001:** the CLI crashed with a raw traceback when Ollama was absent; fixed and verified (7 acceptance cases plus the live reproduction) | PARTIAL | Only PRIME specialists can use it; desktop chat has no local model path | One local engine used by the desktop router too | M | Ollama (not installed) | Loopback only | P1 | Desktop chat answers with Ollama in local mode; fails closed without it |
| llama.cpp / vLLM / SGLang / LM Studio / MLX / exo | `engine/openai_compat_engines.py:_ENGINES` | none | No code | — | MISSING | No other local servers | A single OpenAI-compatible local adapter with a configured base URL | S | The server itself | Loopback only by default | P1 | Contract test against a stub server; discovery lists it |
| Engine discovery and health | `engine/_discovery.py` (probes the registered engines) | `LocalGateway.catalog`, `llm_router.available()`, `prime cli health` | Separate, per-path | `prime-health.json`: 10/10 AVAILABLE | PARTIAL | No unified view of installed, configured, healthy and authorised | One capability registry (Phase 2) | M | — | Read-only probes | P1 | CLI lists engines with all four states |
| Model capability catalog | `intelligence/model_catalog.py` (78 `ModelSpec` entries) | Model lists inside `llm_router.py` | No central catalog | — | MISSING | Context, modality, cost and latency are not recorded per model | Catalog of *measured* entries only (no invented IDs) | M | — | — | P2 | Every routed model has a catalog entry; unknown ones are refused |
| Streaming | `InferenceEngine.stream` | `ui.py` `stream_begin/update/end`, Gemini Live | Present | UI tests pass | IMPLEMENTED | — | — | — | — | — | — | — |
| Structured output and tool calls | `ResponseFormat`, `ToolSpec` | `core/tool_schema.py`, gateway `json_schema` | Schema validation before dispatch | `test_engineering_upgrade` passes | VERIFIED | — | — | — | — | Argument validation is already a boundary | — | — |
| Timeouts, fallback, cooldown | `EngineConnectionError`, `multi.py` | `llm_router` cooldowns; fallback budget fix (engineering upgrade) | Present | Fallback-budget probes pass | VERIFIED | No circuit-breaker metrics | Expose in diagnostics (Phase 4) | S | — | — | P2 | Breaker opens and closes under fault injection |

## B. Local-first and hardware

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LOCAL / HYBRID / CLOUD modes | No enforced mode (`grep local_only`: 0 hits); local engines are its default design | `core/egress.py` (`ai_mode`), `core/tool_runtime.py`, host-side checks in `llm_router`, `omniroute`, `prime/*`, `main.py` | Three enforcement layers (ADR-009) | `tests/test_local_only_mode.py` 88/88; independent review APPROVE after two REJECT rounds; full suite x2 1,418 passed | IMPLEMENTED (`cloud` and `local_only`; `hybrid` in Phase 2) | No UI toggle; no local voice; follow-ups in WP-007b | WP-007b; the hybrid router in Phase 2 | M | — | **Core privacy control** | P1 | Met for `local_only`: zero provider connections in tests; refusals with reasons |
| Hardware detection | `core/config.py:detect_hardware`, `recommend_engine`, `recommend_model` | `actions/system_monitor.py` (psutil, display only) | Not used for decisions | Measured here: Core Ultra 5 225H, 15.5 GB RAM, Intel iGPU, no CUDA | MISSING | Routing ignores hardware | Detect at start; presets for 8, 16 and 32 GB; no assumption that a preset matches | S | psutil (already used) | — | P1 | Detected values match the OS; the recommended preset is reproducible |
| Local speech-to-text | `speech/faster_whisper.py`, `openai_whisper.py` | None in `core/` (an old `core/stt.py` exists only in the git-ignored `backups/`) | — | — | MISSING | Voice depends on Gemini Live (cloud) | Optional faster-whisper behind LOCAL mode | L | faster-whisper and a model (download needs approval) | Audio stays local | P2 | Offline transcription WER on a fixture set |
| Local text-to-speech | `speech/kokoro_tts.py` | None in `core/` (old `core/tts.py` in `backups/` only) | — | — | MISSING | Same | Optional, e.g. Windows SAPI (no download) | M | None for SAPI | — | P2 | Speaks offline in LOCAL mode |
| Wake word | none found | `core/wake_word.py` (openWakeWord, local) | Present | `openwakeword` is not installed in the tested Python (stale lock), so untested here | BLOCKED | Runtime unverified | Restore the declared dependency | S | openwakeword | Local audio | P1 | Detects the fixture clip offline |
| Local embeddings | `tools/storage/embeddings.py` | None (`memory/retrieval.py` is lexical by design) | Docstring: "not by embeddings" | — | MISSING | Semantic recall | See memory section | M | An embedding model (approval) | — | P2 | Recall@K beats lexical on the memory benchmark |

## C. Routing and orchestration

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Complexity and learned routing | `learning/routing/{complexity,heuristic_policy,learned_router}.py` | `core/brain.py:looks_hard`, `core/llm_router.py`, `core/quick_answers.py` (deterministic first) | Heuristics, no learning | Routing evidence in `engineering-evidence/routing-after.json` | PARTIAL | No measured per-model history; no hardware or privacy input | An adaptive router built on the catalog, mode and hardware (Phase 2) | L | Catalog | Privacy class is an input | P1 | Fewer unnecessary model calls on a fixed workload, with accuracy no lower |
| Specialist routing (10 agents) | `agents/manager.py`, templates | `core/prime/router.py`, `desktop.py` | Named-agent, domain-pattern and clarify paths | `test_prime` passes | VERIFIED | — | — | — | — | No scope expansion | — | — |
| Ten specialist agents | Agent templates (generic) | `Agents/*` (ATLAS…CHRONOS), approved digests in `core/prime/approved.py` | 10/10 fingerprints match | 9 suites pass in place. **NEXUS: 4 failures + 3 errors** (see the WP-003 row in section J) | PARTIAL (NEXUS CLI defect) | NEXUS CLI crashes when output is redirected on default Windows | WP-003 | S | Owner re-approval of the NEXUS digest | Integrity digest must be re-approved | P0 | NEXUS suite 115/115 without `PYTHONIOENCODING` |
| DAG planning and execution | `workflow/{graph,engine}.py` | `core/orchestrator.py`, `core/task_engine.py` | DAG check, step states, cancellation | Tests pass | VERIFIED | — | — | — | — | — | — | — |
| Persistent projects and resumable runs | `sessions/`, `learning/spec_search/checkpoint` | `core/prime/projects.py`, `task_engine` persistence, `core/edit_transaction.py` | Stage receipts, journals | `test_prime_repair` passes | VERIFIED | No fault-injection recovery rate yet | Fault-injection suite (Phase 4) | M | — | No repeated external actions | P2 | 95% recovery on the defined scenarios |
| Outcome states (INTENDED…VERIFIED) | No explicit state model found | `core/tool_result.py`, `process_result.py`, `edit_transaction.py`, `prime/artifacts.py` | Evidence types exist; no single state machine | Tests pass | PARTIAL | No uniform state enum across engines | A shared outcome enum mapped onto existing evidence (Phase 3) | M | — | Prevents false success | P1 | Zero false-success results in the deterministic verification set |
| MCP | `mcp/{client,server}.py` | `integrations/mcp_client.py` (client only) | Present | Not run | PARTIAL | No MCP server | Phase 7 | M | — | Authenticated, loopback | P3 | — |
| Agent-to-agent protocol | `a2a/` | none (PRIME uses its own protocol 1.0) | — | — | MISSING | Interop only | Not planned unless needed | — | — | — | P3 | — |

## D. Memory and knowledge

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Facts, conversation, session memory | `memory/{store,service,extractor}.py` | `memory/{memory_manager,conversation_manager,retrieval,safe_store}.py` | Separate stores, safe writes | Memory tests pass | VERIFIED | — | — | — | — | — | — | — |
| Retrieval backends | `tools/storage/{sqlite,bm25,dense,faiss_backend,hybrid,colbert_backend}.py` | `memory/retrieval.py` (word and fuzzy matching) | Lexical only | — | PARTIAL | No FTS, BM25, dense or hybrid; no retrieval metrics | SQLite FTS5 first (standard library), then optional dense (Phase 3) | M | None for FTS5 | Retrieved text is data, never commands | P2 | Recall@K, MRR and nDCG on a fixture set beat the current lexical baseline |
| Document ingestion and citations | `storage/{ingest,chunking}.py` | `actions/file_processor.py` (reads files, no index) | — | — | MISSING | No knowledge base | After FTS5 | M | — | Provenance kept | P2 | Answers cite the chunk ID and file |

## E. Learning and skills

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Execution traces | `traces/{collector,store,analyzer}.py` | `core/self_healing/records.py` (failures only), `core/audit.py` (no message text) | No general trace store | — | MISSING | No opt-in sanitised traces | Opt-in, redacted trace store (Phase 5) | M | — | Redaction is mandatory | P2 | Traces contain no secrets (secret-scanner test) |
| Optimisation (prompts, routing) | `learning/optimize`, `agents/{dspy,gepa,ace}_optimizer.py` | none | — | — | MISSING | — | Regression-gated candidates only (Phase 5) | L | — | Cannot change security policy | P3 | Candidate promoted only after held-out tests |
| Fine-tuning and LoRA | `learning/training/lora.py`, `intelligence/{sft,grpo}_trainer.py` | none | — | — | BLOCKED | No CUDA GPU on this PC | Optional, separate dependencies, owner approval | L | GPU | — | P3 | — |
| Learned skills | `skills/{types,manager,importer,security}.py` (manifests, Ed25519 signatures) | `core/skills/{recorder,runner,schema,store,engine}.py` | Recorded user skills with a schema | Skill tests pass | PARTIAL | No versioned manifest, import or approval lifecycle | A versioned manifest; imports inactive until approved (Phase 3) | M | — | No automatic credentials or memory | P2 | An imported skill stays inactive until approved |

## F. Security

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Permission and confirmation tiers | `security/capabilities.py` (RBAC) | `core/permissions.py`, `confirm.py`, `operation_guard.py` | Risk levels; confirmation at dispatch | `test_agent_core` passes | VERIFIED | Remote-originated commands are not tagged | Source tag on queued commands (WP-002b) | S | — | Boundary | P0 | A remote high-risk command waits for desktop approval |
| **Local API / phone dashboard** | `server/auth_middleware.py` | `dashboard/server.py`, started unconditionally at `main.py:3280-3288` | Binds `0.0.0.0:8000` (HTTP) and `:8001` (TLS). `revoke-devices` does not clear issued tokens (`server.py:383-390`). `device-login` returns the pairing key (`:381`). Plain-text commands accepted (`:398-404`). | WP-002a reproduced 3 defects in-process (TestClient) and fixed them | PARTIAL (on by default on all interfaces; WP-002b open) | Always-on LAN listener; irrevocable bearer tokens | WP-002 (see the backlog) | M | — | **Network boundary** | P0 | See WP-002 |
| Injection and untrusted content | `security/injection_scanner.py`, `taint.py` | PRIME snapshot rules (`core/prime/registry.py`); `core/brain.py` | Specialist-side checks only | Protocol tests pass | PARTIAL | No scanner for browser or retrieved content | Phase 3 | M | — | — | P2 | Synthetic injection corpus is never executed |
| Secret and PII redaction | `security/{boundary,scanner,credential_stripper}.py` | `core/diag_log.py` redaction | Present for diagnostics | Redaction tests pass (synthetic) | PARTIAL | Not applied at every exit point | Reuse for traces and exports | S | — | — | P2 | Scanner finds no synthetic secret in any export |
| SSRF guard | `security/ssrf.py` | none | — | — | MISSING | Web-fetching actions can reach private IPs | Guard for model-chosen URLs | S | — | — | P2 | Requests to 169.254.169.254 and private IPs are refused |
| Audit log | `security/audit.py` (SQLite, Merkle chain) | `core/audit.py` (no message text) | Tamper evidence absent | Tests pass | PARTIAL | No hash chain | Phase 3 | S | — | — | P3 | Tampering is detected |
| Package integrity | `security/signing.py` (Ed25519) | `core/prime/approved.py` (SHA-256 per specialist) | Digest checked before activation | 10/10 match | EQUIVALENT (specialists) | Skills unsigned | Extend to skills | S | — | — | P2 | — |
| Process isolation | `sandbox/runner.py` (Docker), `wasm_runner.py`, `security/subprocess_sandbox.py` | Worker `-I -S`, filtered env, Windows Job object | Present | Worker tests pass | PARTIAL | No container or filesystem isolation | Docker/Podman not installed: BLOCKED for containers; a host-side broker for desktop actions | L | Docker or Podman | — | P2 | — |
| Credential storage | `core/credentials.py` | `integrations/credential_vault.py` (DPAPI) for connectors; **plaintext `config/api_keys.json` for provider keys** | Mixed | — | PARTIAL | Provider keys in plain text | WP-004: migrate to the vault with fallback | M | — | **Secrets** | P0 | No key material left in the JSON file; lookups still work (fakes) |

## G. Scheduling, channels, remote

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Scheduler and recurring jobs | `scheduler/{scheduler,store,tools}.py` (croniter) | `actions/manage_schedule.py`, `actions/proactive.py`, Ultimate reminders (`ultimate/notebook.py`) | Reminders and briefings | Reminder tests pass | PARTIAL | No generic persistent job store with limits and expiry | Phase 6 | M | — | Visible and stoppable | P3 | — |
| Messaging channels | `channels/*` (29 channels) | `integrations/connectors/{gmail,outlook,telegram,whatsapp_*,github,instagram}.py` | Opt-in connectors | Connector tests pass (synthetic) | IMPLEMENTED | Fewer channels | Not a goal by itself | — | — | — | P3 | — |
| Remote control | `channels/webchat.py`, `server/` | `dashboard/` (LAN), `anywhere/` (Tailscale) | See the dashboard row | `test_anywhere_private` passes | PARTIAL | See WP-002 | WP-002 | — | — | — | P0 | — |

## H. Observability and evaluation

| Capability | OpenJarvis path | JARVIS path | Source evidence | Runtime evidence | Status | Gap | Proposed solution | Cx | Deps | Security | Pri | Acceptance criteria |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Telemetry (TTFT, tokens/s, energy, FLOPs) | `telemetry/*` (19 files) | `core/voice_metrics.py`, `output_meter.py`, `diag_log.py`, `tools/engineering_performance.py` | Partial voice metrics | `engineering-evidence/performance.json` | PARTIAL | No per-call TTFT, tokens/s or peak memory | Phase 4 | M | — | Privacy-safe | P2 | Metrics reproducible across 3 runs |
| Energy measurement | `telemetry/energy_{nvidia,amd,apple,rapl}.py` | none | — | — | BLOCKED | Intel on Windows: RAPL is Linux-only; no NVML | Report "unavailable", never an estimate presented as a measurement | — | — | — | P3 | — |
| Benchmark framework | `evals/` (147 files; 38 dataset adapters including mmlu_pro, gpqa, math500, simpleqa, gaia, swebench, livecodebench, frames, taubench, terminalbench) | `tools/domain_benchmark.py`, `domain_cases.py` (synthetic specialist cases) | Synthetic only | `engineering-evidence/domains-after.json` | PARTIAL | No public benchmarks; no 200-scenario suite | Phase 4. Public datasets need download approval. | L | Datasets | Licence per dataset | P2 | Scores reproducible with seeds and versions |
| CI | `.github/workflows/` (14 workflows, including ci, security-sast, desktop) | none | Gravitas detection: `validators: []`, `ci: []` | — | MISSING | No automated gate | WP-005: declare validators, then a CI workflow (owner approval to push) | M | GitHub Actions | Secret scanning | P1 | CI runs the deterministic suites without keys |

## I. JARVIS-only desktop capabilities (no OpenJarvis equivalent in source)

| Capability | JARVIS path | Runtime evidence | Status |
|---|---|---|---|
| Screen OCR (WinRT) and screen understanding | `core/screen_reader.py`, `core/vision.py`, `core/winrt_bridge.py` | Mocked OCR tests pass | VERIFIED (mocked) |
| UI Automation and desktop control | `core/ui_agent.py`, `app_driver.py`, `inputs.py` | Tests pass; live use earlier on this PC | VERIFIED (mocked) |
| Air Cursor hand-gesture control | `core/air_cursor*.py`, `gesture_engine.py`, `hand_tracker.py` | Tests pass; live-tested with the owner on 4–5 Dec | VERIFIED |
| Real-time voice (Gemini Live) | `main.py:JarvisLive` | Not run this session (cloud) | IMPLEMENTED |
| Agent Command Center and Ultimate UI | `ultimate/*` | `ultimate_ui_check.py` 18/18 | VERIFIED (offscreen) |
| Claude-style optional skin | `ultimate/claude_skin.py` | `test_claude_skin.py` (7 tests) | VERIFIED (offscreen) |

## J. Defects found in Phase 0

| ID | Defect | Evidence | Status |
|---|---|---|---|
| WP-001 | `prime cli ask --local-model` printed a raw `ConnectTimeout` traceback and exited 1 without Ollama | Reproduced at `cli.py:74`; acceptance test `tests/test_prime_cli_local.py` | **Fixed and verified** |
| WP-002 | Dashboard: always-on `0.0.0.0` listener; revoke leaves bearer tokens valid; `device-login` echoes the pairing key; plain-text commands accepted | Source lines cited above; council members found the revoke and key-echo issues independently. The council also surfaced the `D:` download escape and the Public network profile; both were verified. | **WP-002a fixed and verified** (revocation, closing revoked sockets, download containment: `tests/test_dashboard_tokens.py`). WP-002b (on-demand, refuse on Public) and WP-002c (HTTPS) are open; WP-002b waits on the owner. |
| WP-003 | NEXUS CLI crashes (`UnicodeEncodeError '\u2192'`) when stdout is redirected under the default Windows cp1252 encoding. Yesterday's package verification set `PYTHONIOENCODING=utf-8`, which hid it. | `engineering/evidence/baseline/specialist-suites.json`; reproduced manually; passes with `PYTHONIOENCODING=utf-8` | Open (P0); a fix needs owner re-approval of the NEXUS digest |
| WP-008 | Remote input must never answer a waiting confirmation | The contract already held in source; now locked by `tests/test_remote_confirmation_contract.py` (10, mutation-checked) | **Verified** |
| WP-019 | Confirmations are off by default, so irreversible phone requests run with no card | `core/confirm.py:124-135, 154-161` | Owner decision |
| — | `test_redesigned_ui.py` intermittent 0xC0000409 at exit | Reproduced 4 of 11 isolated runs on 5 Dec (dies after its 9 tests pass); not seen in the full-suite runs | Pre-existing, intermittent (WP-009) |
