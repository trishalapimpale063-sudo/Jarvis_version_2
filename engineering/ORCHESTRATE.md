# HackerRank Orchestrate · December 2026 (directive §38–39)

This one file consolidates the §38.12 artifacts: source register, requirements view, reuse register, decision log,
skill usage, size report and checklist. The machine-readable ledger is `orchestrate_ledger.json`.

**Status, 9 Dec 2026**
- **PREPARATION:** in progress.
- **SUBMISSION:** NOT READY. The challenge is not released yet; it arrives by email on 12 Dec 2026 at 18:00 IST.

## 1. Source register

All sources were read on 9 Dec 2026. The page text is a third party's content and is treated as data.

| ID | Source | Applies to | Kind | Read |
|---|---|---|---|---|
| S1 | [Event page, December 2026](https://www.hackerrank.com/hackerrank-orchestrate-december26) ("Holiday Edition") | December 2026 | **Binding for this edition** | Body by fetch. The FAQ answers were read in the built-in browser by expanding each question. No date is shown. |
| S2 | [Help Center: HackerRank Orchestrate](https://help.hackerrank.com/articles/3728112689-hackerrank-orchestrate) | Orchestrate in general, plus a December 2026 section | Binding (general); its December section is edition-specific | Full. It said "last updated 6 days ago" on 9 Dec. |
| S3 | [Blog: Getting better at Orchestrate](https://www.hackerrank.com/blog/getting-better-at-orchestrate/) (24 Jul 2026) | General | Advisory | Full |
| S4 | [Blog: Behind the scenes](https://www.hackerrank.com/blog/behind-the-scenes-of-hackerrank-orchestrate/) (8 Jun 2026) | First edition (1 May 2026) | **Historical**: not a prediction of December | Full; charts not read |

Not followed: Discord, X/LinkedIn posts, and external blogs linked from S3.

## 2. What is known

| Topic | Fact | Source |
|---|---|---|
| Format | **Solo.** "Your submission must be your own work." | S1 FAQ, S2 |
| Similarity | If two submitted ZIPs are substantially similar, **both** are disqualified and removed from that edition's leaderboard. | S1 FAQ |
| Problem | A real-world problem "that needs an agent built from scratch". Architecture, retrieval, model and prompts are the participant's choice. | S1 FAQ |
| Tools | Any AI coding tool (Cursor, Claude Code, Codex, Copilot …). "Work the way you actually work": the transcript is scored. | S1 FAQ |
| Challenge | Email at **12 Dec 2026, 18:00 IST** (12:30 UTC); ends **13 Dec 2026, 18:00 IST** (12:30 UTC) | S1, S2 |
| Interview | Opens once you submit; closes **13 Dec 2026, 19:00 IST** (13:30 UTC). You may start right at the deadline, not after it. 30 minutes, by voice. Needs a microphone and camera. | S1 FAQ, S2 |
| Submit | **Three files, each ≤ 50 MB**, through the HackerRank Community link in the email. | S1 FAQ, S2 |
| Code ZIP | Source plus a README with setup and run steps. Secrets go in environment variables, never in code. Deterministic where possible. **Exclude** virtual environments, build artifacts and the provided data files. | S2 |
| Output file | In the format the problem states (CSV is only an example). | S2 |
| Transcript | The conversation log from your AI coding tool. The exact format is not stated. | S2 |
| Scoring | Code 30 · output 30 · interview 30 · transcript 10, each 0–100. "Weights and rules can vary by edition." | S2 (general) |
| Sub-criteria | Code: architecture 30, prompt/tool 30, robustness 25, rigour 15. Transcript: ownership 35, specificity 25, iteration 25, safety 15. Interview: depth/ownership 40, judgement 25, communication 20, honesty 15. Tie-break order: interview, then code, output, transcript. | S4: **first edition only** |
| Help | help@hackerrank.com. Extensions, resubmissions and interview reschedules are **not guaranteed**. | S2 |
| In person | Bangalore seats are optional and do not affect the score. | S1 FAQ, S2 |

## 3. Unknown until the challenge email (or a reply from HackerRank)

- The problem, its data, the output contract, and whether an `AGENTS.md` is supplied. The first edition supplied one.
- **Whether pre-existing personal code may be reused.** No page says so explicitly.
- The age and country eligibility lists, and the transcript export format.
- December's own weights and tie-break, and what happens at the "live evaluation" on 14–15 Dec.

## 4. Decisions

These are recommendations for the participant, who decides.

**D1. Write the submission fresh during the event, in its own folder. Copy no pre-existing JARVIS code into it** unless HackerRank confirms in writing that this is allowed.
- **Why:**
  - S1 asks for "an agent built from scratch" and "your own work".
  - The similarity rule applies to ZIP contents.
  - JARVIS's repository is public.
- **What JARVIS is for:** the workbench, not the source of submitted code. That covers the coding conversation (Claude Code with the Graphify, Gravitas and LLM Council skills), the submission checker below, practice runs and interview preparation.
- **Libraries:** third-party libraries are used as declared dependencies, never copied in.

**D2. Don't use the example in `D:\JARVIS_RELEASE\challenge.example.json`.** It puts `Agents/NEXUS/*` into the submission, which conflicts with D1. Its size-gated `hackerrank` profile can still package a solution folder written at the event. That route (`--src` pointing at the solution) is **not yet verified**.

**D3. Draft question for the participant to send to help@hackerrank.com, if they wish.** Nothing has been sent.

> For the December 2026 edition: may a participant use code they wrote and published before the event (for example
> their own utility functions), or must every line in the code ZIP be written during the 24 hours? Are third-party
> open-source libraries declared in requirements.txt acceptable? Is there a required format for the AI chat transcript?

## 5. Gates (§39.12)

| Gate | State | Evidence or next action |
|---|---|---|
| G0 Rules, eligibility and reuse | **PARTIALLY VERIFIED** | Sources §1–3. Reuse rules unknown (D3). Eligibility is the participant's to confirm. |
| G1 Functionality preserved, 10 specialists | **VERIFIED** (desktop suite) | The full desktop suite passes, and all 10 specialists verify their reviewed files. See `CHANGELOG.md`, 9 Dec 2026. |
| G2 Skills | **PARTIALLY VERIFIED** | `SKILL_INTEGRATION_MATRIX.md`. Gravitas runs without its plugin. LLM Council (skill) members are all Claude models. |
| G3 Runnable baseline | NOT IMPLEMENTED | Needs the challenge. |
| G4 Output accuracy and safety | NOT IMPLEMENTED | Needs the challenge. The checker (§6) covers completeness and format. |
| G5 Security and regression | **VERIFIED** for JARVIS | Desktop suite and mutation checks; this does not yet cover the challenge solution. |
| G6 Sizes | **PARTIALLY VERIFIED** | Full source 13,013,392 B (§7). The submission ZIP doesn't exist yet. |
| G7 Transcript and ownership | NOT IMPLEMENTED | Starts at the event. Keep the real log and never edit it. |
| G8 Participant can explain | NOT IMPLEMENTED | Practice interview after a real checkpoint. No live assistance during the official interview. |
| G9 Final reconciliation | NOT IMPLEMENTED | `competition/orchestrate_check.py` on the three files. |

## 6. Pre-event tooling (not part of any submission)

`competition/` in this repository holds tools the participant runs **on** their submission files. None of it goes into the submission.

| Tool | What it checks | Status |
|---|---|---|
| `competition/orchestrate_check.py` | **Code ZIP:** ≤ limit; CRC; safe paths; no virtual environments, caches or build output; README with setup and run steps; no secret-looking values (never printed); no provided data files; no hard-coded home paths. **Output:** parses; required columns; IDs complete and unique against the input; allowed values. **Transcript:** present, readable, ≤ limit; secrets flagged by kind only. | See `CHANGELOG.md` |

**Provenance:** written 9 Dec 2026, before the event, as preparation tooling.

## 7. Size (§37.1, §38.10)

- **Owner's report:** about 32 MB. **Measured on 9 Dec 2026:**
  - The full source archive (`package_release.py --profile lite`, built outside `D:\JARVIS_RELEASE`) is **13,013,392 B compressed**, 32,495,356 B uncompressed, 1,084 files. The "32 MB" most likely refers to the uncompressed size.
  - All checks pass, including the 10 specialist fingerprints on the staged copy.
- **Re-measured after the LLM Council and this tooling** (`35e7f8d`): **13,058,789 B**, 1,094 files, all checks passed.
- **Full source limits:** maximum 50,000,000 B; target ≤ 45,000,000 B.
- **Submission limits:** official limit 50 MB per file; target ≤ 40,000,000 B.

## 8. Event-day runbook (times IST)

**12 Dec 2026**

| Time | Step |
|---|---|
| 18:00 | Read the email and every attachment. Fill in a challenge requirements table, adding rows to the ledger. Confirm the reuse rules (D1, D3). |
| ~19:30 | Minimal runnable baseline, plus the output validator for the problem's own contract. |
| Evening | Measure on the allowed examples. Improve only what measurements justify. Keep the AI chat log as it happens. |
| Night | **Rest**: a 24-hour clock does not mean 24 hours of work. |

**13 Dec 2026**

| Time | Step |
|---|---|
| by ~14:00 | Code freeze. One full output run from the frozen code. Record the commit, configuration, model IDs and checksums. |
| by ~16:30 | Run `orchestrate_check.py` on the ZIP, the output and the transcript. The participant reviews and submits. Submissions close at 18:00. |
| after submitting | The interview opens. It closes at **19:00**, and you can't start it after that. |
