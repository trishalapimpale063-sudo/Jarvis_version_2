# Architecture and engineering decisions

Each record states the decision, the alternatives considered and the evidence it rests on. Newest first.

---

## ADR-016 · Voice enrolment: a local pitch and vocal-tract check that can only add a confirmation (21 Dec 2026)

**Context.** The owner's main complaint is JARVIS acting on other people's voices. The 21 Dec upgrade (reports 01–14,
done by another tool) built the Ctrl+Space bar but left speaker enrolment NOT IMPLEMENTED: no trained verifier was
installed, and installing one needs approval.

**Decision.** Add `core/voice_print.py`, numpy only. It compares two measurements: median pitch, and the shift of the
spectral resonance pattern on a log-frequency axis (vocal-tract length). The command bar uses it in one place. A
transcript in a clearly different voice is shown for Enter instead of running. Emergency phrases are exempt. Nothing
changes until the owner enrols.

**Alternatives.**
1. *MFCC statistics with a Gaussian divergence.* Measured first. It rejected the owner on 62% of trials (100% on
   clean speech), because noise moved the statistics more than the speaker did. Discarded.
2. *A trained embedding model (ECAPA, x-vector, Resemblyzer).* Better accuracy, but it is a new dependency plus a
   model download, which needs approval. It is still not security.
3. *Blocking on mismatch.* Rejected. With a 7% false-reject rate near the laptop, blocking would lock the owner out.
   Review costs one key press.

**Evidence.** 5,400 simulated comparisons (two Windows voices at three playback rates, five noise conditions, the
bar's real noise filter) in `Jarvis_Upgraded/reports/voice-print-20261221/`. Owner wrongly flagged 0–7% near the
laptop and 24% across the room. Opposite-sex voices accepted 0–3%. Near-twin voices accepted 7–27%. No real voice
was tested.

**Consequences.** One file of about 120 numbers per owner, which is personal data and is deletable from the bar.
The live conversation path is not checked, because it streams audio to Gemini and can't hold a sentence for review.

## ADR-015 · OpenJarvis capabilities adapted, not imported (10 Dec 2026)

**Context.** The comparison with OpenJarvis (rated 8.2 vs JARVIS 6.7 on 9 Dec) and `FEATURE_PARITY_MATRIX.md` listed
the same gaps: no protection against an AI tool call reading keys or deleting unnamed files (0 of 4 attacks blocked); no
local model for desktop chat; no other local servers; no semantic memory; no scheduled agent; no OpenAI-compatible
endpoint; no model-call traces.

**Decision.** Port the four highest-value areas by adapting OpenJarvis's code (Apache-2.0) into JARVIS's own
architecture, never by adding OpenJarvis as a dependency:

* every rule sits behind `core/tool_runtime.invoke`, the one doorway, so no route can skip it;
* settings live in `config/api_keys.json`;
* local-only stays governed by `core/egress.py`. Discovery only probes addresses egress allows, so ADR-009 is unchanged.

Each adapted file names its OpenJarvis source and changes. Licence and notices are in `THIRD_PARTY_NOTICES.md`.

**Choices worth recording.**

1. **Safety asks with `always=True`.** Confirmation cards are off by default (12 Nov 2026), so an ask that respected
   that setting would never stop anything. Safety asks are about actions the user did not request, so they always show.
2. **Turn state is process-wide, not a context variable.** Tool calls run on executors that do not carry context. The
   stricter rules (unnamed changes, taint, local addresses) apply only while a user turn is active (15-minute expiry),
   so UI shortcuts and tests without a turn behave as before. Protected files are refused always.
3. **The SSRF check does no DNS lookup.** A desktop browser resolves names itself, and a lookup on every navigation
   would slow it down and fail offline. Literal, disguised and local-suffix hosts are judged instead.
4. **No new required dependency.** Cron is a small built-in parser (no croniter), the API server uses the standard
   library, the knowledge store uses SQLite FTS5 and numpy (already required), and PDF/Word stay optional.
5. **Traces store metadata only.** OpenJarvis stores queries and messages. JARVIS does not.

**Consequences.** Four new tools (`knowledge_base`, `routines`, `ai_usage`, and the existing tools now guarded) and
100 tests. Not ported: OpenJarvis's 30 messaging channels, 40 connectors, Docker/WASM sandboxes, evals and the
self-learning router. Those are larger and lower value for a single-user Windows assistant.

## ADR-014 · HackerRank Orchestrate: JARVIS is the workbench, not the submission (9 Dec 2026)

**Evidence.** The official sources were read on 9 Dec 2026 (`ORCHESTRATE.md` §1). The December page's FAQ says:

- the problem "needs an agent built from scratch";
- the submission "must be your own work";
- two substantially similar ZIPs are **both** disqualified.

No source states whether personal pre-existing code may be reused.

**Decisions:**

- **D1.** The submission is written during the event, in its own folder, and contains no copied JARVIS code unless HackerRank confirms otherwise.
  - JARVIS serves as the workbench: the coding conversation with its skills, a pre-upload checker, practice and interview preparation.
  - A draft clarification question is in `ORCHESTRATE.md` §4 for the participant to send if they wish. Nothing has been sent.
- **D2.** The example spec in `D:\JARVIS_RELEASE\challenge.example.json` copies `Agents/NEXUS/*` into the submission. It conflicts with D1 and must not be used.
- **D3.** The first reusable capability is `competition/orchestrate_check.py`. It checks the three upload files against the published rules and the problem's own output contract, and is **outside** every submission.
  - It refuses virtual environments, caches, build output, `.env` files, secret-looking values (reported by kind and line, never the value) and provided data files. Data files are found by content, with line endings normalised, so a re-saved copy is still found.
  - It reconciles output IDs against the input, and checks the allowed values and required fields.

**Rejected:**

- Pre-building a challenge pipeline (ingestion, agent loop, prompt templates) for reuse in the submission. That conflicts with "built from scratch" and raises the similarity risk.
- Eleven separate `ORCHESTRATE_*.md` files. The directive (§39.3) asks for one canonical ledger: `ORCHESTRATE.md` plus `orchestrate_ledger.json`.

**Verification:** 39 tests on synthetic files. All 15 gates were mutation-checked: each one disabled makes a test fail. The checker has not been independently reviewed yet.

---

## ADR-013 · LLM Council inside JARVIS (9 Dec 2026)

**Request.** The owner asked to "integrate the LLM council in my project" (9 Dec 2026). The method is karpathy/llm-council: first answers, then anonymous peer review, then a chairman. It is re-implemented in `core/council.py`; no code was copied. The developer skill (Claude subagents) is unchanged and separate.

**Decisions:**

- **Members**
  - **Cloud:** one seat per provider with a usable key, in the owner's order for hard questions, at most 4. Today that is OpenAI, Gemini and DeepSeek.
  - Each member is pinned with the new `llm_router.chat(only=…)`. There is no fallback to another provider, so a member is always the model it claims to be, and the provider normal chat sticks to is not affected.
  - **Local:** Ollama models on loopback fill seats when there are fewer than two cloud members. They are the only members in local-only mode.
- **What is sent:** only the question. No memory, files or chat history.
- **Anonymity:**
  - Labels are shuffled, so no label means a fixed provider.
  - Reviewers never see member names or model names.
  - Frame lines an answer tries to forge are removed.
  - Answers and reviews are presented as material, not instructions.
- **Rankings:** only complete rankings count, and the last `FINAL RANKING` wins.
- **Chairman:** the owner's first-choice member chairs, with the others standing in if it fails. If nobody can chair, the best-ranked answer stands, with a note saying so.
- **Budget:** 200 s overall. Peer review is skipped with a note when time is short. The tool time limit is 240 s for voice and chat.
- **Ways in:**
  - typed "ask the council: …" (`core/command_router.py`; it ignores council tax, city councils and council meetings);
  - voice, through the `llm_council` tool (level 1: it only answers);
  - the Ultimate **LLM Council** window. It shows which providers receive the question and how many model calls it makes before you ask, and a one-member "council" is labelled as a single answer.

**Rejected:**

- Using `prefer=`: it falls back silently, so two seats could be the same model.
- Sending JARVIS's memory for better answers: that is a privacy cost the owner didn't ask for.
- Letting the best-ranked member chair: predictability, and the owner's chosen model, come first.

**Independent review** (read-only reviewer agent) found 4 must-fix and 10 should-fix defects. All are fixed and tested.

**Must fix:**

- A stopped council could still show its answer. My own test asserted this.
- Stop in chat or voice did not reach the council.
- Rankings were misread after characters such as "ß", which grow when uppercased.
- The typed rule flattened multi-line questions.

**Should fix:**

- Frames could be forged. They now carry a random marker per stage.
- Answers could name their author. They are now anonymised and members are told not to.
- The typed rule caught local-government phrases. It now needs "LLM/AI council", "quick council" or "council:".
- Council timeouts put normal chat's models into cooldown. Pinned turns now record only key, model and quota facts.
- A slow member could starve the chairman. Stage 1 is capped at 75 s, with a 20 s grace once two members have answered.
- Stop now takes effect within about 0.2 s.
- Local seats exclude embedding models, run one at a time, and get shortened prompts.
- Voice:
  - it now sends the owner's own words;
  - it is no longer refused when a question mentions building;
  - it has a Stop event.
- The window no longer shows an old answer under a new question, and it loads no resources.
- Self-healing never repeats a council run.

**Verification:**

- `tests/test_council.py` (66 tests) and `tests/test_council_hardening.py` (26) use stand-in members and providers only.
- **Mutation checks:** 44 mutants; every safeguard fails a test when disabled. Two are deliberate double layers, caught when removed together: the Stop check after the chairman's reply alongside the final one, and the `(?!-)` guard alongside the separator set.
- Full desktop suite: **1,601 passed, 1 skipped, 0 failed**. `ultimate_ui_check` passes 19 of 19.
- **Not run:** a real council question against the paid providers. That needs the owner's OK, since it makes at least 7 model calls.

---

## ADR-012 · Ultimate made useful day to day (9 Dec 2026)

**Owner's choices** (asked 9 Dec 2026):

- Copilot may read apps the owner approves.
- Your World becomes a real dashboard.
- Visual Hub works offline.
- Rarely used items move under **More**.
- Voice-off fallbacks were not chosen.
- The repo ideas (second AI provider, redaction, local-model setup, offline speech) were **not approved** and were not built.

**Evidence.** The logs held no Ultimate exceptions. The problems were usefulness:

- Copilot was fixed to three apps.
- Your World was off by default and showed three lines.
- Visual Hub needed the model, and the Gemini quota is often exhausted (`RESOURCE_EXHAUSTED` in the logs).

**Decisions:**

- **Copilot approvals**
  - Each approval is a process name stored in `config/ultimate.json` (`copilot_apps`, at most 40) and confirmed in a dialog.
  - `NEVER_COPILOT` (sign-in, consent and password-manager processes) is refused when loading, when approving and when reading. A hand-edited settings file therefore cannot add them.
  - The `SENSITIVE` title filter and `public_labels_only` apply to approved apps too.
  - Reading still happens only when the owner presses *Read selected window*.
- **Your World**
  - The dashboard is on by default and reads only local data.
  - Reminders come from the scripts `actions/reminder.py` writes (no Task Scheduler query, which took about 7 s).
  - Weather is the only network use. It runs on a button press, is refused in local-only mode and never opens a browser. The `briefing` preference stays only so older settings files still load.
- **Visual Hub:** `visual_spec.from_text` turns arrows, `label: number` pairs, `topic: a, b` and lists into a document that must pass `Visual.parse`. MUSE's hub contract test (`MUSE_HUB_REFERENCE` set to this folder) still passes.

**Rejected:**

- Approving by window title. Titles change and can be spoofed by any app.
- Reading the full Task Scheduler for reminders (too slow).
- Fetching the weather on open, because that would make a network call the owner didn't ask for.

**Verification:**

- `tests/test_ultimate_real_use.py` (50 tests). 18 safeguards were mutation-checked: each one disabled makes a test fail.
- `tools/ultimate_ui_check.py` passes 18 of 18, and the menu check now asserts all 11 features are reachable.

**Independent review** (read-only reviewer) found these, all fixed and tested:

- The title filter missed "Login", "Signin", "Saved Passwords", "InPrivate", "Two-factor" and "Log on". It now covers them; ordinary titles such as "Plugin manager" and "Signing a PDF" stay readable.
- The blocked-app list gained more password managers and hosts that run many apps (`ApplicationFrameHost.exe`, `explorer.exe`, `python.exe` …), since approving a host would approve every app it runs. Only names an approval can store are offered.
- Your World's *Refresh* ignored the off switch. Switching off, or changing the city, now discards results still on their way, and only one weather check runs at a time.
- In Visual Hub, a slow AI result could replace a newer local drawing. Pressing Enter on a sentence with commas drew a two-box flowchart.

---

## ADR-011 · Specialist routing: measure what the user receives; hand back automatic picks that cannot answer (9 Dec 2026)

**Measured.** Two labelled sets: 120 tuning cases, and 110 held-out cases written by a separate agent from the specialists' job descriptions only, without the router code. `tools/routing_eval.py` scores them. The baseline was 59/120 and 58/110. Nearly every miss was "no specialist where one was expected". Threshold/margin sweeps changed at most one case.

**Then the specialists were run on those requests** (`--outcomes`: offline, no model, like a routed chat request). Without files they mostly return template text:

- FORGE and SENTINEL: `blocked` (they need a file scope);
- ATLAS: "Provide named inputs…", even for "How much will 5000 grow to in 10 years at 7%?";
- ORACLE: "Insufficient evidence";
- QUANTUM: asks for a dataset.

Today's router already sent 19 of 120 and 18 of 110 requests to such dead ends, for example "Explain photosynthesis" or "review my code for bugs". Raising recall would have made JARVIS worse.

**Decisions:**

1. In `core/prime/desktop.consult`, when the router picked the specialists automatically and none of them `completed`, return `None` **only for capability gaps**. These are the codes in `CAPABILITY_GAPS`: no file or tool granted, input or topic missing, outside the field. JARVIS then answers as it already does when a specialist is disabled.
   - Everything else still shows the specialist's reply, as before:
     - policy refusals such as `sensitive_input` (a pasted card number or password) and `deceptive_practice`;
     - any unknown code;
     - `requires_confirmation`;
     - integrity stops such as `incompatible` (a modified package) and empty results;
     - a refusal or failure with no reason;
     - a cancelled request.
   - Without this, a refused card number would have gone on to the general model.
   - Owner-chosen specialists are unchanged: "ask X", `@x`, also after the wake word ("Jarvis, ask athena …"), "run a statistical analysis …", `agent=`, a scope, the Agents panel.
   - No permission check changes. The hand-back takes the same path as an unrouted request.
2. Generic words no longer pick a specialist on their own:
   - `permission`, `privacy`, `derive` and `workflow` now need context;
   - "don't create the UI yet" drops only the design pick, so "don't build it yet; review our authentication" still reaches SENTINEL.
3. `THRESHOLD`/`MARGIN` stay at 0.47/0.12; the sweep found nothing better. The vocabulary was not widened, for the reason above.

**Result** (before → after):

| | Tuning set | Held-out set |
|---|---|---|
| Labels correct | 59 → 64 of 120 | 58 → 58 of 110 |
| False specialist | 5 → 0 | 2 → 0 |
| Dead-end replies | 19 → 1 (the remaining one is `@forge`, owner-chosen) | 18 → 0 |

Held-out details:

- The 2 cases fixed were false alarms. One of them had received CHRONOS's "Project proposal prepared." to "my morning routine workflow is a mess, cheer me up".
- The 2 that no longer route are privacy/permission questions. SENTINEL was blocked on them anyway, so the user receives the same thing.
- Those 4 held-out cases were read after tuning ended, and nothing was tuned on them.

Evidence: `engineering/evidence/routing/` (`before.json`, `after-fallback.json`, `after.json`).

**Rejected:**

- Widening the router's vocabulary from the manifests' `routing_keywords`. They are too generic ("explain", "study", "project", "reminder").
- Counting `partial` as answered. ORACLE's partial reply is "Insufficient evidence".

**Independent review** (read-only reviewer) found two must-fix defects in the first version of decision 1. Both are fixed, with tests that use stand-ins and the real ATLAS, TITAN and FORGE:

- "Jarvis, ask X" was treated as an automatic pick. The raw text was tested before the wake word was removed.
- Policy refusals, confirmations and integrity stops were handed back. A refused card number would have reached the general model.

After the fix the eval numbers are unchanged: the sets contain only capability gaps. The voice hand-back now tells the live model to answer the user itself.

**Not claimed.** These numbers measure routing and what text comes back, not answer quality. Whether JARVIS's own answer is good needs a model and was not measured. Found in passing, and recorded as WP-023: ATHENA "completes" "how many moles are in 36 grams of water" with a generic sentence instead of 2 mol.

**Verification:**

- `tests/test_routing_quality.py` (41 tests) holds the recorded scores, with false specialist = 0 on both sets.
- 16 routing safeguards were mutation-checked.

---

## ADR-010 · Stage 1: specialist fingerprint over the git-tracked list, LF-normalised (6 Dec 2026)

**Problem (reproduced).** On fresh clones, `Package.verify()` passed 0 of 10 specialists (CRLF checkout) and 1 of 10
(LF checkout, only NEXUS).

**Measured cause.** The stage's "likely cause" was untracked files, but **no package folder held any**. The cause was
line endings:
- The working copy's package files had mixed endings per file (for example ATHENA 13 CRLF + 16 LF).
- Git normalises them on checkout, and the old fingerprint hashed raw bytes.
- For all ten agents, the number of differing files equalled the number of files with the "other" ending.
- NEXUS's files were all LF, which is why it alone matched on Linux.

**Decision.**

- **Text vs binary.** Text is hashed with CRLF→LF; binary byte for byte, using git's own test (a NUL byte in the first
  8000 bytes). `__pycache__` stays excluded.
- **OS-independent order.** Paths are sorted as POSIX strings, because `WindowsPath` sorts case-insensitively.
- **What is approved.** `approved.py` now holds `FILES` (each package's `git ls-files` list) next to `DIGESTS`, and the
  digest covers exactly those files.
- **Strictness kept.** `verify()` refuses when the folder's file set differs from `FILES`, so an extra or missing file
  is still refused, as before. Covering only tracked files without this check would have let an injected untracked
  file go unnoticed, loosening a safety check (rule 5).
- **The tool.** `tools/update_digests.py` regenerates both from git-tracked files only. It refuses to write when a
  package folder holds untracked files, and always asks the product repository (`git -C <repo root>`), because NEXUS,
  QUANTUM and `Jarvis_Upgraded` can hold nested `.git` folders locally.
- **Fail closed.** If `FILES` is missing (an older `approved.py`), every specialist is refused.

**Evidence.**
- Fresh clones: 10/10 on both line-ending conventions.
- `tests/test_specialist_digests.py` (6 tests: fresh copy; CRLF/LF; extra, missing and changed files; sort order)
  catches each of 3 mutations: no normalisation, no file-set check, case-insensitive sort.
- NEXUS's digest was unchanged by the new algorithm until its own fix (its files were already LF).

**Digests re-approved in this stage, by owner decision:**
- all ten (new algorithm);
- NEXUS (UTF-8 CLI fix);
- FORGE (`testpaths`);
- MUSE and QUANTUM (`test` extras).

**Recorded, not fixed (outside Stage 1):**

- **FORGE stale bytecode (owner: fix later).** `forge/patching.py:95` copies the original file's timestamp onto the
  patched file (`shutil.copystat`). After a same-length fix (for example `+` → `*`), size and timestamp match the
  cached `.pyc`, so Python can keep running the old code. It showed up as `test_native_python_fixture` failing after
  pytest had collected `examples/calculator`, and passing once that cache was removed. `testpaths` stops the
  collection; the product bug remains.
- **Some contract tests never run.** They look for the desktop code under `Agents\Jarvis_Upgraded\...`, a wrong
  path, so they always skip with that reason: MUSE `tests/test_contract.py` (`ultimate\visual_spec.py`) and SENTINEL
  `tests/test_protocol.py` (`core\permissions.py`). CHRONOS's "Desktop reference unavailable" (`test_delivery.py`) is
  to be checked for the same cause. Backlog WP-021.

---

## ADR-009 · WP-007: local-only mode, redesigned after an independent REJECT (6 Dec 2026)

**Context.** Cloud model calls are spread over about 30 call sites, each with its own client library: requests,
google-genai on httpx, websockets, and a Rust client inside duckduckgo_search.

**First design (rejected).** One `sys.addaudithook` hook allowed every loopback destination and refused everything
else. The independent reviewer (separate agent, read-only, loopback-only experiments) showed four blocking leaks:

1. DuckDuckGo search uses a Rust HTTP client (primp) that raises no audit events.
2. A loopback or system proxy carries requests out: the hook only sees `127.0.0.1:<proxy>`.
3. The weather tool's automatic fallback opens the browser with the query (another process).
4. Unreadable settings fell back to `cloud`.

**Decision: three layers, each documented in `core/egress.py`.**

1. **Features.** `core/tool_runtime.invoke`, which every tool call passes through, refuses internet-dependent tools
   unless the owner names them in `local_only_allow_tools`. `require_network()` runs before each native-client search.
2. **Hook (backstop).**
   - Loopback is allowed only to ports this process listens on, plus allow-listed endpoints (default: Ollama
     11434). Proxies and forwarders such as OmniRoute are refused.
   - LAN only by explicit `IP[:port]`.
   - Browser and shell hand-offs of web addresses, `pip install` and downloaders are refused.
3. **Host-side grants.**
   - Specialists' online permission is refused by the host.
   - Cloud voice, the phone dashboard and JARVIS Anywhere do not start.
   - `llm_router` and the OmniRoute entry points refuse with a clear reason.
   - `_ask_live` never falls back to the cloud voice model.

**Second review (REJECT, fixed).** The refusal list used the module name `media_player`, but the tool is registered as `play_media`. So "play X on spotify" ran, and its fallback handed `spotify:search:X` to the Spotify app. The test had looped over my own list, so it could not catch a wrong name.

Fixes:
- The list is now built from registered tool names, including the email and browser tool families.
- A new test fails if any listed name is not a registered tool.
- Hand-offs now refuse every URI scheme except a short list of local Windows schemes (app links such as `spotify:` and `whatsapp://`), and local internet-shortcut files (`.url`).
- Both fixes are mutation-checked.

Recorded, not fixed (non-blocking):
- `ui_task` can still type into a browser window.
- An unreadable settings file fails closed for one session only, because `safe_store` moves it aside; the API keys are lost with it.
- The loopback self-listen check depends on psutil, which is declared in requirements.

**Settings.** A missing settings file means a fresh install, so `cloud`. An unreadable one, or any unknown value,
means `local_only`.

**Rejected:**

- *Guarding each call site.* It misses future code.
- *Monkeypatching `socket`.* Global mutable state.
- *Windows Firewall rules.* That changes system security settings and needs the owner's explicit approval; offered
  for later.
- *"hybrid" now.* It needs the Phase 2 router.

**Evidence.**

- `tests/test_local_only_mode.py`: 88 tests.
- The first version's tests were written first and failed for the right reasons. One exposed a real leak: the cloud
  voice model answering a failed text request.
- **Mutation check: 13 safeguards, each disabled alone, are each caught by at least one test.** Files were restored
  byte-identical.
- Re-review and full-suite results are recorded in `CURRENT_STATE.md`.

**Known limits:**

- On Windows, asyncio connections to IP literals skip audit events. No in-app caller exists today.
- Other native networking code is outside the hook's sight unless guarded at the feature level.
- Ollama "cloud" models are filtered by name and remote flags only.
- No UI toggle yet.
- A run-time switch does not close an open voice session; the change takes full effect at restart.
- The `main.py` gating of the dashboard and Anywhere is code-reviewed, not unit-tested.
- The `projects.py` backstop has no dedicated test.

---

## ADR-008 · A test pattern of mine made a later Qt test abort; bisected and replaced (5 Dec 2026)

**Symptom.** After the review fixes, two full runs died (exit 127, no summary) at exactly the same test, #896
`test_realtime_reminders.py::test_minimized_deadline_alert_waits_for_explicit_acknowledgement`. The Windows Application
log shows `Qt6Core.dll` exception `0xc0000409` for this family of aborts.

**Evidence, not assumption:**

| Run | Result |
|---|---|
| That file alone | 4/4 pass |
| With the new tests in one process | 4/4 pass |
| Full suite with output capture off (`-s`) | 1,329 passed |
| Committed baseline `9095622` exported to a separate folder, full suite, capture on | 1,305 passed |
| E1: current tree without `test_dashboard_tokens.py` | passes |
| E2: current tree with only the two newest tests deselected | passes, 1,327 |

**First hypothesis (from single runs): not confirmed.** E1 and E2 each passed once, pointing at the two tests that used
`with TestClient(app) as client`. Both were rewritten to run on the WebSocket's own event loop (`ws.portal.call(...)`
with an in-loop `httpx.ASGITransport` POST). That is closer to production anyway, and both still fail when the fix is
disabled. **But checkpoint-3 run 1 aborted again at the same test #896, while run 2 passed (1,329).** So single
passing runs were not enough evidence, and the cause is not established.

**Update.** Full runs with output capture on aborted at #896 in 4 of 5 runs while the two live-socket revoke tests were present, and in 0 of 6 runs without them. Those tests were replaced with stand-in-socket tests (7 tests in the file; each part of the fix, disabled on its own, fails exactly one test). **A full-suite confirmation run with the replacement tests has NOT been done yet.** That is the first step next session.

**Status.** Confirmed on 6 Dec 2026: with the replacement tests, 3 of 3 full runs with capture on passed (1,330 passed, 1 skipped, 0 failed each). The native Qt mechanism is still unexplained, so the lesson stands: do not hold a live test-server WebSocket open while the server closes it. The abort is a native Qt fail-fast inside a test
that pumps the Qt event loop (`QTest.qWait`) while earlier tests' windows still exist. It is recorded as an open
item, not explained away.

---

## ADR-007 · Independent review of WP-001 and WP-002a: rejected, fixed, approved (5 Dec 2026)

**Process (directive §25).** A separate reviewer agent (Claude opus, read-only, told to look for reasons to reject)
reviewed the diffs. **This is a separate agent, not a separate vendor.**

**First verdict: REJECT.**

- **Blocking.** The shipped phone page only *receives* on `/ws`; commands go by POST. So the post-revoke check, which
  ran after `receive_json()`, never fired. A revoked phone kept receiving every broadcast: the owner's spoken words and
  JARVIS's replies. My test covered only the sending path, which the real client never uses.
- **Non-blocking.**
  - WP-001 missed `AttributeError`.
  - Revoke kept pending pairing codes valid.
  - The test wrote a file into the working folder.
  - Accepted limitations: any token holder can revoke, and the caller keeps its token; in-flight requests complete;
    hand-placed dot-files cannot be downloaded.

**Fix.**

- Sockets record their token.
- Revoke closes every socket whose token is gone (`_close_revoked_sockets`) and clears pending codes.
- `broadcast()` skips revoked sockets, as defence in depth.
- WP-001 catches `AttributeError`.
- Two new tests cover the receive path and the microphone socket, run through `client.portal.call` on the server's
  event loop. A mutation check (close call and filter disabled) made both fail without hanging. The file was restored
  byte-identical.

**Second verdict: APPROVE.** Remaining non-blocking notes:

1. There is a single-`await` window between the token check and `accept()`. A socket revoked inside it gets the
   history replay its token could already read, then nothing more.
2. Revoke closes sockets one at a time, so with uvicorn's legacy websockets backend a non-responding client could slow
   the revoke response. Privacy is unaffected, thanks to the broadcast filter.
3. A test hangs rather than fails if only the close call is removed and the filter kept.
4. `except RuntimeError` in the socket handlers is broad.

These are recorded, not changed now, so that the full-suite evidence matches the committed code. They are candidates
for WP-002b, which reworks this code anyway.

---

## ADR-006 · Dashboard work is split; first slice changes no user-visible behaviour (5 Dec 2026)

**Decision.** WP-002 is split.

- **WP-002a (done)** fixes three defects without changing how a phone pairs or connects:
  - revoking devices now also ends every other bearer token;
  - an open `/ws` or `/ws/phone-audio` socket whose token was revoked is closed;
  - downloads are confined to the uploads folder.
- **WP-002b**, on-demand listener with Public-network refusal, changes behaviour. It waits for the owner's choice of
  default.
- **WP-002c**, HTTPS by default, follows that.

**Kept on purpose.** `/api/device-login` still returns the session key. `dashboard/static/login.html:158-176` uses it to
restore client-side AES after a reconnect. Removing it, as one council member proposed, would silently downgrade
reconnected phones to plaintext commands. It is retired together with WP-002c, when TLS makes the AES layer
unnecessary.

**Evidence.** `tests/test_dashboard_tokens.py`: 3 cases failed before the change (the revoked token still got 200; a
revoked WebSocket queued "delete everything"; `GET /uploads/D:secret.txt` returned a file from outside the folder), and
4/4 pass after it.

---

## ADR-005 · LLM Council outcome: Phase 1 order and dashboard hardening (5 Dec 2026)

**Method.** The `llm-council` skill: three Claude members (opus, sonnet, haiku) answered independently, three fresh
reviewers ranked the anonymised answers, and this session acted as chairman. **This is Claude reviewing Claude, not an
independent multi-vendor review.** No other model providers were used (privacy and budget).

| Member | Average rank (3 reviewers, lower is better) |
|---|---|
| opus | 1.00 |
| sonnet | 2.00 |
| haiku | 3.00 |

**Where they agreed:**

- The dashboard is the top Phase 1 item: the only network-reachable path to desktop automation, and on by default.
- Revocation does not end issued tokens.
- An on-demand listener, behind a flag, is the right first hardening.
- Memory retrieval, traces and learning belong to later phases.

**Facts surfaced by the council and then verified by the chairman in source or on the machine:**

- `GET /uploads/D:main.py` resolves outside the uploads folder. Verified with the exact sanitiser, then reproduced
  through the app.
- The current Wi-Fi is categorised **Public**, and six enabled inbound Allow rules for Python cover the Public
  profile. Checked read-only with `Get-NetConnectionProfile` and `Get-NetFirewallRule`. So the LAN listener is
  reachable by anyone on that network.
- `config/certs` does not exist, so today the dashboard is plain HTTP on 8000 only. Port 8001 runs only with
  certificates, and then both ports use TLS.
- The pairing key is 6 characters from 31 symbols (≈8.9 × 10⁸ combinations). The AES key is
  SHA-256(pairing key + fixed salt), so the AES layer is obfuscation, not a secret independent of the pairing key.
- Phone commands reach the text brain as `source="popup"` (`main.py:3018-3020`), so a phone "yes" cannot confirm a
  pending action on that path. **Not yet verified:** the path while the Gemini voice session is live, which is WP-008.

**Where they disagreed (kept, not averaged):**

1. *Provider keys vs the remote-command contract.* Sonnet ranked the plaintext-key migration second. Opus ranked it
   fourth, because `config/api_keys.json` is git-ignored with no history, and DPAPI does not stop malware running as
   the same user. **Chairman:** the keys stay P0 but come after the dashboard and the remote contract. The file is
   outside git, and the exposure is local.
2. *Interface binding vs source-IP filtering.* Sonnet preferred a source-IP middleware, because binding breaks on DHCP
   changes. Opus pointed out that neither helps on a Public Wi-Fi, where attackers have private addresses too.
   **Chairman:** the Public-profile refusal is the control that matters. Binding and filtering are defence in depth.
3. *Removing the device-login key echo* (haiku). Rejected for now; see ADR-006.

**Rejected claims after checking:**

- "CryptoJS is downloaded at import." The file is committed (`dashboard/static/crypto-js.min.js`, sha256
  `769a555d…`), so no download happens. The download path without an integrity check remains as a low-priority item.
- "No path traversal in uploads." False; see above.

---

## ADR-004 · NEXUS CLI encoding defect needs the owner's digest approval (5 Dec 2026)

**Context.** The NEXUS CLI writes `→` to stdout. With a redirected stdout under Windows' default cp1252 it raises
`UnicodeEncodeError`: 4 failures and 3 errors in its own suite. The earlier package verification set
`PYTHONIOENCODING=utf-8` and hid this.

**Decision.** The fix belongs in `Agents/NEXUS/nexus/__main__.py`: reconfigure stdout to UTF-8, or use
`errors="backslashreplace"` the way `core/prime/cli.py` already does. Any change to a specialist package changes its
SHA-256. `SECURITY_REVIEW.md` requires a human review before `core/prime/approved.py` is updated. **No change has been
made.** It waits for the owner to approve re-approving the NEXUS digest after reviewing the diff.

**Rejected:**

- Setting `PYTHONIOENCODING` in the tests. That weakens a valid test.
- Updating the digest without review. That bypasses an integrity control.

---

## ADR-003 · WP-001 fixed at the CLI, not in the gateway (5 Dec 2026)

**Context.** `LocalGateway.installed()` raises `requests` exceptions by design. The desktop callers
(`ultimate/agents.py:312`, `LocalGateway.complete`, `AutoLocalGateway.complete`) already catch them. Only
`core/prime/cli.py:74` did not.

**Decision.** Catch `requests.RequestException`, `KeyError`, `TypeError` and `ValueError` at that call. Print one line
to stderr and return exit code 2, the code the CLI already uses for a run that cannot complete. `requests` is imported
inside the branch, so `cli list` and `cli health` gain no new import.

**Rejected:**

- Making `installed()` swallow errors. Other callers rely on the exception to say "service unavailable", not "zero
  models".
- `parser.error`. This is not a usage error.

**Gravitas policy record:**

```json
{"planning": "direct", "context_depth": "dependency", "verification_depth": "impact", "delegation": "none",
 "reason_codes": ["single-call-site", "callers-already-guarded"]}
```

---

## ADR-002 · Persistent state lives in `engineering/` in the outer repository (5 Dec 2026)

The outer repo (`Jarvis_version_2`) is the primary product named by the directive. Raw evidence logs stay under
`engineering/evidence/`. Large generated artifacts (Graphify output, the OpenJarvis clone) stay outside the
repositories and are regenerated by the commands in `SESSION_HANDOFF.md`. This keeps the source archive small
(directive §37.1).

---

## ADR-001 · OpenJarvis is read, not run, in Phase 0 (5 Dec 2026)

Running its tests needs its dependency set installed (about 25 runtime packages including `datasets`, `posthog` and
`python-telegram-bot`, plus dev extras). Dependency installation was not authorised. The comparison is therefore
**source-level only**. No runtime superiority or inferiority is claimed. A three-way runtime comparison (directive
§24) needs the owner's approval to create an isolated environment for OpenJarvis.
