# Regression and acceptance results

**IMPLEMENTED AND AUTOMATED TESTED** for the isolated regression suite. [Baseline text](ultimate-20261221-1949/baseline.txt) · [Final text](ultimate-20261221-1949/release.txt) · [Final test cases](ultimate-20261221-1949/release.xml)

| Run | Passed | Failed | Errors | Skipped | Warnings | Duration |
|---|---:|---:|---:|---:|---:|---:|
| Before changes | 2,007 | 0 | 0 | 1 | 20 | 326.74 s |
| First complete rerun | 1,994 | 22 | 15 | 1 | 18 | 280.20 s |
| Second complete rerun | 2,032 | 1 | 0 | 1 | 19 | 329.81 s |
| Final source | 2,035 | 0 | 0 | 1 | 18 | 345.83 s |
| Independent rerun, same source (later on 21 Dec) | 2,035 | 0 | 0 | 1 | 20 | 401.47 s |
| After voice enrolment, first run | crashed | | | | | |
| After voice enrolment, rerun | 2,041 | 0 | 0 | 1 | 18 | 283.52 s |
| After the wake-word fix (source as of 22:01) | 2,046 | 0 | 0 | 1 | 19 | 372.55 s |
| Combined with the other tool's local dictation (source as of 23:13) | 2,065 | 0 | 0 | 1 | 18 | 338.09 s |

Voice enrolment added 6 tests and changed no existing test. [Before](voice-print-20261221/regression-before.txt) · [crashed run](voice-print-20261221/regression-after-crash.txt) · [after](voice-print-20261221/regression-after.txt). The first run after the change stopped with a Windows access violation inside Qt at test 1,917 (`test_ultimate_real_use.py`). That is about 100 tests before the new ones run. The file passed alone four times out of four, and the whole suite then passed. Treat it as an intermittent crash in long single-process Qt runs, like the one behind the existing skip. It was not investigated further.

The wake-word fix added 5 tests ([log](wake-word-20261221/regression-after.txt)). That run copied the source at about 22:01. From 22:06 another tool edited hotkey.py, command_bar.py, audio_devices.py, main.py, ui.py and panel.py, and added local dictation. Its last change was at 23:02. The combined run started at 23:13, after 11 minutes with no file changes, and nothing changed while it ran ([log](wake-word-20261221/regression-combined.txt)). It includes that tool's 19 new tests. The voice check in the bar's decode step survived its rewrite.

The baseline and final runs also reported 18 passing subtests. The baseline skip remains tests/test_straight_quick_screen.py line 260, a pre-existing guard against a Qt abort. No old test was removed or relaxed. The first rerun exposed an early panel timer reference and a scheduled status check lost at disconnect. [First rerun](ultimate-20261221-1949/final.txt). The remaining [second-rerun failure](ultimate-20261221-1949/regression.txt) was a voice configuration builder assuming every host already had a command bar. It now supports hosts without one. The test runner reported a file in use while removing a temporary fixture directory. No personal files were removed.

The [64-command dry run](ultimate-20261221-1949/commands-final.json) matched the expected tool or direct handler on all rows. An [earlier pass](ultimate-20261221-1949/commands.json) missed “remind me in 10 minutes to study”. The added rule handles time before the reminder message. These checks did not actually set volume, send messages, save reminders, run learned workflows, delete files or perform irreversible operations.

## Final comparison

| Feature | Original problem | Root cause | Changes made | Test performed | Actual result | Remaining limitation |
|---|---|---|---|---|---|---|
| Desktop startup | Background availability unclear | Dashboard and voice started together | Tray and separate mode supervisor | Existing shortcut and isolated Windows launch | One responsive hidden dashboard | Real boot after sign-in untested |
| Shortcut | No requested tap and hold bar | Legacy live-only shortcut | Native reservation, release poll, watchdog | 100 simulated cycles and native message | Focused with zero empty dispatches | No physical key test |
| Microphone | Wrong text, idle chatter | General dictation and continuously active services | Intentional capture, noise rejection, command grammar and confidence review | Synthetic PCM through Windows speech | Correct Calculator and combined example | Personal voice untested |
| Duplicates | Repeated action risk | Retries and concurrent input deliveries | IDs, receipts, session guards, startup reservation | 15 repeated IDs, 50 competing launches | 15 tool calls, one launch | No universal cross-channel exactly-once guarantee |
| Profile | Wrong or missing profile | Ambiguous name and order | Exact metadata, chooser, aliases and order | Headless temporary Chrome | Correct folder, one process launch | Assign college yourself |
| Search and learning | Missing personal context | No folder association or phrase match | Places, index scope, existing skill engine | Routing and skill checks | All 64 commands matched | No automatic foundation-model training |
| Providers | No independent selection at bar | Split voice and text paths | Role pins, vault, limits, optional speech | Catalogues and simulated API responses | Two catalogues accessible | Paid generation not tested |
| Screen | No ambient understanding in bar | UI and recognition paths disconnected | Opt-in UIA cache, one-shot OCR and consent | Twelve native control scans | All twelve observations correct | Real diagram explanation untested |
| Guidance | Missing pointer | No semantic state loop in bar | Click-through outline, state checks, Notepad allowlist | Synthetic controls and Windows test window | Correct step selection | Live automatic theme change untested |
| Parallel jobs | Shared cancellation and visibility | One conversational lock | Explicit specialist route and job view | Two, three, five and 40 job runs | Jobs finished. One cancellation isolated | Conversation still serialized |
| Voice enrolment | Bar ran commands in anyone's voice | No speaker signal at all | Local pitch and vocal-tract print, Enter required on mismatch | 6 tests, 5,400 simulated comparisons | Owner flagged 0–7% near the laptop, opposite-sex voices accepted 0–3% | Your own voice untested; similar voices match; not security |
| Resources | Background service overhead | Voice monitors and frequent hidden refresh | Power profiles, pause and timer throttling | 45-second native standby | Median 0.107% CPU and 228.266 MiB | No full-day soak |

[Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Known gaps](13_REMAINING_LIMITATIONS.md)

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
