# Engineering changelog

## 22 Dec 2026 · Specialist project saves survive a briefly locked file

- `core/prime/artifacts.py`, `atomic()`: `os.replace` is retried on `PermissionError`, five tries over 0.5 s, the same
  timing as `memory/safe_store.py`. One refused save of `state.json` used to end the project with steps not run.
- Tests: two in `tests/test_prime_repair.py`. One holds the real file open for 0.3 s; it failed with WinError 5 before the fix.
  The other checks that a file that stays locked still raises, keeps the old state and leaves no temporary file.
- Repeat runs: 2 of 9 stopped early before, 0 of 33 after, with 3 refused saves recovered.
- Same pattern without a retry, not changed: the `os.replace` calls in `core/task_engine.py` and `core/prime/registry.py`.

## 21 Dec 2026 · Voice enrolment for the command bar; Hey Jarvis wake word installed and fixed

- The JARVIS Ultimate upgrade directive was carried out earlier the same day by another tool. Reports 01–14 are in
  `Jarvis_Upgraded/reports/`. An independent rerun of the full suite before this change gave 2,035 passed, 1 skipped.
- New `core/voice_print.py`. The bar commands "enrol my voice" and "forget my voice" are added, plus Command settings →
  My voice. A different voice now waits for Enter. ADR-016.
- Tests: `tests/test_voice_print.py`, 6 cases. Simulated accuracy: `reports/03_MICROPHONE_RELIABILITY.md`.
- Wake word installed with the owner's approval: openwakeword 0.6.0 and onnxruntime 1.32.0 (plus scipy and
  scikit-learn) and the hey_jarvis model.
- `core/wake_word.py` fixes:
  - The model is cleared at a detection and the rest of that sentence is skipped for 1 s. It had fired 20–22 times per
    phrase.
  - `reset()` is called from `JarvisLive.sleep()`. A stale phrase had re-woken JARVIS right after each sleep.
  - `_drain()` keeps the stop marker. It had been able to leave the thread waiting forever.
- Tests: `tests/test_wake_word_once.py`, 5 cases. Evidence: `Jarvis_Upgraded/reports/wake-word-20261221/`.

## 20 Dec 2026 · Noisy hall: noise no longer cancels answers

- Live config: `activity_handling=NO_INTERRUPTION`, input transcription `language_codes` en-IN, hi-IN, kn-IN; both dropped together if refused.
- The microphone callback waits (`_reply_due_until`, 8 s at most) between an understood request and its answer.
- Bluetooth-earbud microphone support was added and removed the same day, at the owner's request. Details: `CHANGELOG.md`.

## 19 Dec 2026 · Faster everyday tasks (working tree, not committed)

- Websites by name or address go straight to the site's own page (`core/sites.py`), instead of waiting for an app window and then the vision agent. Live: 0.9–2.2 s.
- Chrome and Edge start on a profile, so the picker no longer blocks a task. Named profiles and incognito are supported.
- WhatsApp: a 30 s start allowance, no wait when an app isn't installed, and no typing into its loading screen.
- YouTube play no longer pauses a video it has just started. Live: 3.4–5.0 s, against 10.5 s and unverified before.
- Details and evidence: `CHANGELOG.md` (19 Dec entry) and `engineering-evidence/task-speed-20261219.json`.
- Tests: `tests/test_fast_tasks.py`, 68 cases.

## 10 Dec 2026 · Safety layer, local AI chat, document memory, routines, API server and traces ported from OpenJarvis (branch `feature/openjarvis-port`)

**Added (ADR-015; guide: `engineering/OPENJARVIS_PORT.md`)**

- **Safety layer** (`core/safety/`): protected files and folders are refused to AI tool calls; optional allowed folders; deleting, moving, renaming or overwriting something the user did not name asks first, even with confirmation cards off; instructions hidden in files, pages or screens are labelled and taint the rest of the request; keys and tokens are removed from tool output; cloud metadata addresses are refused.
- **Local AI chat** (`core/providers/local_provider.py`): Ollama, LM Studio, llama.cpp, vLLM, Jan or any OpenAI-compatible server. Local-only mode answers with it instead of refusing; cloud mode falls back to it.
- **Document memory** (`core/knowledge/`, tool `knowledge_base`): index folders; search by words (BM25) and, with a local embedding model, by meaning; protected files never indexed.
- **Routines** (`core/routines/`, tool `routines`): saved requests JARVIS runs on a schedule, checked like typed requests.
- **API server** (`core/api_server.py`): OpenAI-compatible, loopback only, token, chat only. Off by default.
- **Traces** (`core/traces.py`, tool `ai_usage`): one metadata-only line per model call.

**Tests:** 100 new tests in four files, all without network, keys or models. The four file attacks from the independent comparison report (unnamed delete, injected delete, `~/.ssh` read, `/etc/passwd` read) are stopped. Desktop suite on Linux: no new failures (remaining failures are Windows-only modules, as before).

**Credits:** adapted from OpenJarvis (Apache-2.0), see `THIRD_PARTY_NOTICES.md` and `third_party/OpenJarvis/LICENSE`.

## 9 Dec 2026 · LLM Council in JARVIS; HackerRank Orchestrate preparation (branch `feature/llm-council`)

**Added (LLM Council, ADR-013)**

- **How it works:** several AI models answer your question on their own, rank each other's anonymous answers, and a chairman writes one answer that keeps the disagreements visible.
- **Members:**
  - cloud: each provider you have a key for (today OpenAI, Gemini and DeepSeek), each pinned to itself;
  - local-only mode: Ollama models only.
- **What is sent:** only the question.
- **Ways in:**
  - type **"ask the council: …"** (add "quick" to skip the review);
  - say it to voice;
  - open **Ultimate → LLM Council**, which shows who receives the question and how many model calls it makes before you ask.
- `llm_router.chat(only=…)` keeps a turn on one provider. Existing callers are unchanged.

**Added (competition preparation, ADR-014)**

- `engineering/ORCHESTRATE.md` and `orchestrate_ledger.json`: the official sources read on 9 Dec, the rules, the unknowns, gates G0–G9 and the event-day runbook.
- `competition/orchestrate_check.py`: pre-upload checks for the code ZIP, the output and the transcript. Preparation tooling, never part of a submission.

**Tests:** `tests/test_council.py` (66), `tests/test_council_hardening.py` (26) and `competition/tests/test_orchestrate_check.py` (39), with no network, keys or models. 44 + 15 mutants were checked. Full desktop suite: 1,601 passed, 1 skipped, 0 failed.

**Review.** An independent review of the council found 4 must-fix and 10 should-fix defects. All are fixed, and none reached a commit. See ADR-013.

## 9 Dec 2026 · Ultimate made useful, specialist routing measured (branch `feature/ultimate-real-use`)

**Changed (Ultimate)**

- **Desktop Copilot** can read apps you approve one at a time (*Approve another app…*), besides Notepad, VS Code and Acrobat.
  - Password-manager, sign-in and consent apps can never be approved.
  - Password and sign-in screens stay blocked in every app.
  - *Forget added apps* undoes all approvals.
- **Your World** is a dashboard, on by default:
  - today's to-dos and reminders;
  - upcoming Windows reminders;
  - AI mode and voice;
  - specialists verified against their reviewed files;
  - battery, memory and disk.

  An optional weather check (Experience settings → *Weather city*) runs only when you press it, and never in local-only mode.
- **Visual Hub** has *Draw locally* (also the Enter key). Typing `Plan -> Build -> Ship`, `Jan: 4, Feb: 7`, `Jarvis: voice, memory` or a list draws it with no AI and nothing sent.
- **Menu:** *Save a desktop background*, *Performance & privacy* and *Take the tour* moved under **More**. Nothing was removed.

**Changed (routing, ADR-011)**

- When JARVIS picks a specialist by itself and the specialist cannot do the request, JARVIS now answers instead of replying with template text such as "Task blocked. Missing task or host grant…". This affected 18 of 110 held-out requests, now 0. "Cannot do" covers missing files, input or topic, or a request outside the specialist's field. Safety refusals (a pasted card number, a deceptive plan), confirmations and integrity warnings are still shown, as before.
- Everyday words (permission, privacy, derive, workflow, "don't create the UI yet") no longer send conversation to a specialist. False specialist went 5 → 0 on the tuning set and 2 → 0 on the held-out set.
- Specialists you choose ("ask athena", also after "Jarvis,", `@forge`, the Agents panel) behave as before.

**Added**

- `tools/routing_eval.py` and `tests/fixtures/routing/`: 120 tuning cases and 110 held-out cases written independently.
- `tests/test_routing_quality.py` (41 tests) and `tests/test_ultimate_real_use.py` (50 tests); no network, keys or models. 34 safeguards were mutation-checked.

**Review.** An independent read-only review found 2 must-fix defects in the first hand-back (owner-chosen picks after "Jarvis,"; safety refusals handed back) and 2 should-fix ones (gaps in the sign-in title filter; *Refresh* ignored the off switch). All are fixed and tested, together with most nice-to-haves. See ADR-011 and ADR-012.

**Not changed:** the `gemini-*-latest` fallback names. The one 404 in the logs (3 Dec, API v1, memory summary) does not show they fail everywhere, and they are already tried last.

## 6 Dec 2026 · Stage 1: specialist integrity check and basic CI (branch `stage1/specialist-integrity-ci`)

**Correction (9 Dec 2026).** The CI workflow below was written on 6 Dec but could not be pushed until 9 Dec. Its first
runs on GitHub then failed on fresh runners in three jobs. They had passed only on this PC:

- **QUANTUM, on Ubuntu and Windows, 4 failures.**
  - Two plugin tests needed QUANTUM's own `.venv`. They now skip with that reason, and a new test covers the "not installed" reply.
  - The RAM-limit test needed `psutil`, which is now in the `test` extra.
  - A test pinned scikit-learn to "1.9". It now compares with the installed version.
  - QUANTUM's digest was re-approved; only QUANTUM changed.
- **MUSE, on Windows, 1 failure.** A golden HTML file was checked out with CRLF line endings. A root `.gitattributes` now keeps it LF; this fails the same way in any fresh Windows clone.

"Passes on Ubuntu and Windows" was therefore claimed before it had been observed.

**Fixed**

- **Specialist digests work on fresh clones** (Windows and Linux). The fingerprint covers the approved, git-tracked
  file list with text normalised to LF; an extra or missing file is still refused. `approved.py` regenerated with the
  new `Jarvis_Upgraded/tools/update_digests.py`. See ADR-010.
- **NEXUS CLI** reads and writes UTF-8, so redirected output no longer crashes on Windows (7 test failures).
- **FORGE:** pytest collects `tests/` only, never the deliberately broken `examples/calculator`.
- **MUSE / QUANTUM:** tests that need Pillow or openpyxl skip with a reason when missing. Each package gains a `test`
  extra.
- **ORACLE:** the PDF test checks the worker's isolated interpreter before running.

**Added**

- `tests/test_specialist_digests.py`: all 10 verify on a fresh copy of tracked files; the safety properties are
  mutation-checked.
- `.github/workflows/ci.yml`: the 10 specialist suites plus the digest check and `ruff` syntax lint, on ubuntu-latest
  and windows-latest, Python 3.13.

**Recorded for later:** FORGE stale-bytecode bug after same-length patches; MUSE contract test with a wrong peer path.

## 6 Dec 2026 · WP-007: local-only mode

**Added**

- `ai_mode` setting with `cloud` (default, unchanged behaviour) and `local_only`, in `Jarvis_Upgraded/core/egress.py`.
- In `local_only`:
  - internet tools, cloud models, OmniRoute, cloud voice, the phone dashboard, JARVIS Anywhere, specialist online research, browser and app-link hand-offs, and downloads are refused with a reason;
  - Ollama on loopback keeps working;
  - unknown or unreadable settings fail closed.
- `tests/test_local_only_mode.py` (88 tests, no network use) and `engineering/LOCAL_AI_GUIDE.md`.

**Review.** Independent review: REJECT, REJECT, then APPROVE. Four leaks found in the first design and one wrong tool name in the second were fixed. See ADR-009.

## 5 Dec 2026 · Phase 0 complete, Phase 1 started (branch `v3/phase0-audit` in both repositories)

**Added**

- `engineering/`: persistent state (this folder), baseline evidence, parity matrix, council record.
- `Jarvis_Upgraded/tests/test_prime_cli_local.py`: WP-001 acceptance tests (8).
- `Jarvis_Upgraded/tests/test_dashboard_tokens.py`: WP-002a acceptance tests (6).
- `Jarvis_Upgraded/tests/test_remote_confirmation_contract.py`: WP-008, which locks the rule that phone input can never
  answer a confirmation waiting on the PC (10 tests: 9 mutation-checked, plus a structural guard).

**Fixed**

- **WP-001.** `python -m core.prime.cli ask --local-model` no longer prints a traceback when the local model service
  is absent or malformed. It prints one line and exits 2 (`core/prime/cli.py`).
- **WP-002a.** Phone dashboard (`dashboard/server.py`):
  - `POST /api/revoke-devices` now also ends every other bearer token;
  - open `/ws` and `/ws/phone-audio` sockets with a revoked token are closed at once, and broadcasts skip them (independent
    review found the first version only checked the sending path);
  - pending pairing codes are cleared;
  - `GET /uploads/{name}` can no longer serve files outside the uploads folder (drive-relative names such as
    `D:main.py` used to escape).

- **WP-011.** `D:\JARVIS_RELEASE\package_release.py`: the default `lite` archive now fails over 50,000,000 B and
  warns over 45,000,000 B (previously only the `hackerrank` profile had a limit).

**Corrected**

- `D:\JARVIS_RELEASE\VERIFICATION_REPORT.md`: the specialist pass rate held only with `PYTHONIOENCODING=utf-8`; NEXUS
  fails under default Windows settings (WP-003).

**Unchanged on purpose**

- Phone pairing, QR login and the device-login key echo, which encrypted reconnects need (ADR-006).
- All ten specialist packages and their approved digests.
