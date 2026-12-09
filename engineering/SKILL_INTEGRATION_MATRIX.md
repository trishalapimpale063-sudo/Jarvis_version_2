# Skill integration matrix (directive §37)

All three mandatory skills are **developer-workspace skills**. They help engineer JARVIS and are not part of the
running JARVIS application. None was reinstalled, updated, modified or disabled.

| | Graphify | Gravitas | LLM Council |
|---|---|---|---|
| Installed at | `%USERPROFILE%\.claude\skills\graphify` (skill) plus Python package `graphifyy` in the user site-packages | `%USERPROFILE%\.claude\skills\gravitas` (plus `gravitas-highstakes`, `-python` and `-typescript` companion skills) | `%USERPROFILE%\.claude\skills\llm-council` |
| Version / identity | `.graphify_version` = **0.9.122**; `importlib.metadata.version('graphifyy')` = 0.9.122 | No version field. `SKILL.md` SHA-256 `68d04b80b741…50dc` (from `scripts/doctor.py`). Licence MIT (SKILL.md front matter) | No version field. A method adaptation of karpathy/llm-council using Claude subagents. No licence file in the skill folder |
| Repository origin | Python package `graphifyy` (PyPI); no git metadata in the skill folder | No git metadata; installed earlier in this project's history | No git metadata; installed earlier in this project's history |
| Discovery | Claude Code skill listing; CLI `graphify` on PATH | Claude Code skill listing; `scripts/doctor.py` reports `gravitas_core_detected: true` | Claude Code skill listing |
| Dependencies | Python 3.13 with graphifyy. AST extraction needs no API key or model. | Python for its scripts. The **Native plugin** (`gravitas_verify`, hooks) is **not installed**: `native_plugin_detected: false` | The Agent tool with model overrides (opus, sonnet, haiku) |
| Permissions | Reads source; writes only to `graphify-out/` | Scripts read the project; `verify.py` runs commands (not run here) | Members and reviewers are instructed not to edit; read-only use |
| Included in the source ZIP? | No. Developer tool; regenerate with `graphify update <path>`. `graphify-out/` is not shipped. | No (developer tool) | No (developer tool) |

## Use in this phase

| Skill | What it was used for | Output | Decision it informed |
|---|---|---|---|
| **Graphify** | `graphify update` on `Jarvis_Upgraded` (incremental) and on `OpenJarvis/src` (new); `graphify god-nodes` on both | JARVIS 6,499 nodes, 17,100 edges, 197 communities. OpenJarvis 12,949 nodes, 31,306 edges, 462 communities. Hubs listed in `ARCHITECTURE_MAP.md`. | JARVIS wiring concentrates in `JarvisLive` and `MainWindow` (R-07: keep changes narrow). OpenJarvis concentrates on typed records and registries, which shaped WP-014 (capability registry). Every conclusion was checked in source. |
| **Gravitas** | Followed its workflow (recon → policy record → acceptance test first → smallest change → verify → report). Ran `scripts/doctor.py` and `scripts/detect_project.py` | `validators: []`, `ci: []`, `suggested_budget: deep` for JARVIS | WP-005 (declare validators and CI). Policy record for WP-001 in `DECISIONS.md` ADR-003. |
| **LLM Council** | Phase 1 ranking and the dashboard-hardening design: 3 members plus 3 anonymous reviewers | Ranks: opus 1.00, sonnet 2.00, haiku 3.00. Surfaced two facts the chairman then verified: the uploads drive-letter escape, and the Public network profile. | WP-002 split and order, WP-008 added, disagreements recorded (`DECISIONS.md` ADR-005) |

## Verification status (directive §37.5)

| Test | Graphify | Gravitas | LLM Council |
|---|---|---|---|
| Smoke | `graphify --help` lists commands. **Pass** | `doctor.py` runs and reports the core detected. **Pass** | Skill loads; Stage 1 returned 3/3 answers. **Pass** |
| Functional | `update` built both graphs; `god-nodes` returned hubs that match source (e.g. `JarvisLive` in `main.py`). **Pass** | `detect_project.py` produced a correct project profile (Python, tests present, no validators or CI, matching manual inspection). **Pass** | Full 3-stage run: 3 answers, 3 parseable rankings, synthesis with preserved disagreements. **Pass** |
| Failure handling | Not exercised (no failing input tried) | `verify.py` and its validator discovery depend on the missing Native plugin and fall back to plain `pytest -q`. For JARVIS that fallback is wrong: tests must run through `tools/run_tests.py`. **Limitation recorded; not run.** | A member answer with a factual error ("no path traversal") was caught by 3/3 reviewers. **Pass** |
| Overall | **VERIFIED** (developer workspace) | **PARTIALLY VERIFIED**: core skill and scripts work; the Native plugin and hooks are absent | **VERIFIED** (developer workspace), with the limitation that all members are Claude models |

**Cross-skill workflow used:**

1. Graphify for structure.
2. Source reading to confirm it.
3. Gravitas discipline for each work package.
4. LLM Council to rank and challenge the plan.
5. The chairman verified every new claim on the machine before acting.

**Limitations:**

- The council is not a multi-vendor review.
- Graphify graphs are structural, not runtime evidence.
- Gravitas's hook-level enforcement is not active, so its rules were followed by discipline, not enforced by hooks.

**Availability in a separate Claude workspace:** these skills live in this PC's user profile. A Claude workspace
elsewhere does not have them unless they are installed there. Reinstall commands belong to each skill's own source
(Graphify: `pip install graphifyy==0.9.122` then `graphify install --platform claude`). Gravitas and LLM Council have
no recorded source URL, so copying the skill folders is the reproducible route. This is recorded as an open item, not
solved.

## LLM Council in the JARVIS runtime (9 Dec 2026, ADR-013)

The developer skill above is unchanged. JARVIS now also has its own council (`Jarvis_Upgraded/core/council.py`). It
uses the same three stages, but its members are JARVIS's configured providers, not Claude subagents:

- **Cloud:** one seat per provider with a key; today OpenAI, Gemini and DeepSeek, so it is a multi-vendor council.
- **Local:** Ollama models in local-only mode.

| | Runtime LLM Council |
|---|---|
| Kind | Runtime feature: typed "ask the council: …", voice tool `llm_council`, Ultimate **LLM Council** window |
| Licence / origin | Method from karpathy/llm-council; code is JARVIS's own (no code copied) |
| Permissions | Tool level 1 (only answers). Sends the question only. Local-only mode uses only `127.0.0.1:11434`. |
| Smoke | The window opens and lists members in `ultimate_ui_check` (19/19). **Pass** |
| Functional | Three stages with anonymous review, ranking and chairman, using stand-in members (`tests/test_council.py` and `test_council_hardening.py`, 92 tests). **Pass** |
| Failure handling | Members that fail, unreadable reviews, a chairman that fails, being stopped, time running short, no members. **Pass** |
| Live run | **Not run.** A real question makes 7 paid model calls and needs the owner's approval. |
| Overall | **PARTIALLY VERIFIED**, pending one live run |

**Skill use in the 9 Dec work packages:**

- **Gravitas:** its discipline was applied (read before edit, evidence before claims, mutation checks).
- **Graphify:** not used. The changes touched known files, and a targeted search was enough.
- **LLM Council skill:** not invoked. The task was to build the runtime council, and it was reviewed by an independent reviewer agent instead.
