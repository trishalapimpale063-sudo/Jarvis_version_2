# Architecture and engineering decisions

Each record states the decision, the alternatives considered and the evidence it rests on. Newest first.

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
