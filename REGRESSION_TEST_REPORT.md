# Desktop regression report

## Freefall window and voice sessions

The [desktop shortcut](engineering-evidence/ff-launch.json) opened the standalone Freefall interface in 2.97 seconds without starting a session. The [Windows fixture](engineering-evidence/ff-second.txt) rejected a password field, highlighted the named control in Guide and read the displayed reference 48217 using Qwen3-VL 2B. Drive toggled the sample switch and invoked Preview in sequence. The sample app independently recorded both events. The first image question took 39.1 seconds. Native controls are faster for direct requests.

The [voice check](engineering-evidence/ff-speech.txt) passed two synthesized English utterances through Whisper Small. The [combined session](engineering-evidence/ff-voice-last.txt) used synthetic microphone data and a real temporary Windows form. The wake phrase triggered one Preview action. Windows speech output went to a test file and two simulated Esc events stopped the session. No personal window or live microphone recording was needed.

A [model-driven request](engineering-evidence/ff-live-goal.txt) to navigate to the project preview used local vision to choose the button. The sample app confirmed the click after about 48 seconds. Windows reported input during the action, so Freefall paused before further work. A [follow-up fixture](engineering-evidence/ff-scoped.txt) used the new native label lookup to read the reference in 0.1 seconds. The [corrected preview](engineering-evidence/ff-highlight.png) shows the highlight aligned at 125% Windows scaling. The [isolated engine check](engineering-evidence/ff-engine.txt) exercised the planner with simulated controls, including blocked actions and manual takeover.

The [full suite during integration](engineering-evidence/ff-suite.txt) passed 1,830 tests and 18 subtests in 266.13 seconds. There were 20 warnings, one pre-existing Qt skip and a file locked during temporary workspace cleanup. No paid API calls were used. The [user guide](FREEFALL_WINDOWS.md) describes the scope of the local Windows integration.

## App memory, multi-step requests and Freefall

The [Freefall installation check](engineering-evidence/freefall-install.json) verified version 0.3.0 in an isolated environment, checked its dependencies and exercised its task store. The module used by JARVIS matches the installed file byte for byte. See the [user guide](APP_MEMORY_AND_TASKS.md) for controls and limitations.

The [focused run](engineering-evidence/personal-results.txt) passed 33 tests. It covers the original Google request, mixed app and research steps, retries, cancellation, page selection, source links, voice transcripts and activity totals. An earlier [reordered run](engineering-evidence/personal-reordered.txt) passed 425 tests with one existing skip after the voice fixture began restoring the tool registry.

The [two-topic chat test](engineering-evidence/personal-multi.txt) completed both searches with six public links and no pending work. A [single-topic request](engineering-evidence/personal-web.txt) also produced a local Ollama summary. The [three-step example](engineering-evidence/personal-mixed.txt) combined simulated Calculator and Notepad launches with live public research. Google yielded no usable links during those checks. The reader used Bing and Wikipedia references. These checks used the real chat and tool code in a disposable workspace with paid model paths blocked. Web results and the availability of a summary can vary.

The [desktop check](engineering-evidence/personal-dialog.txt) used simulated foreground activity and verified that pausing stopped the timer. The [shortcut check](engineering-evidence/shortcut-personal.json) opened a visible window in 6.3 seconds using a copy of the installed shortcut with disposable settings. Voice tests used simulated transcripts. Paid API spend was $0.

Two full runs stopped during the orb animation. Diagnostics identified a callback from a previously closed themed window. A regression test reproduced the retained style cache. After switching the cleanup callback to a bound method, [17 theme and chat tests](engineering-evidence/skin-release.txt) passed together. The [full suite](engineering-evidence/personal-complete.txt) then passed 1,813 tests and 18 subtests in 242.90 seconds with 19 warnings and one pre-existing Qt skip at `tests/test_straight_quick_screen.py:260`. The harness reported a locked file during cleanup, so some temporary test folders remain. Python compilation and Git whitespace checks passed for the changed code.

## Screen reading and control selection

The [full local suite](engineering-evidence/screen-final.txt) passed 1,779 tests and 18 subtests in 246.50 seconds. It reported 18 warnings and one existing Qt skip at `tests/test_straight_quick_screen.py:260`. Paid API spend was $0. The test harness reported a locked file during cleanup of its temporary workspace. Python compilation and the Git whitespace check passed for the changed code.

The [baseline](engineering-evidence/screen-before.json) and [retest](engineering-evidence/screen-after.json) use the same 78 synthetic requests on each path. There are 58 requests with a single correct target and 20 that require a pause. The cases emphasize repeated labels, missing landmarks, adjacent numbers, and similar names. They exercise the matcher directly with model hints disabled. These results measure these fixtures only.

| Path and run | Correct target | Correct pause | Wrong selection | Missed target |
| --- | ---: | ---: | ---: | ---: |
| Skydive before | 17 | 19 | 1 | 41 |
| Skydive after | 58 | 20 | 0 | 0 |
| Desktop before | 21 | 10 | 21 | 26 |
| Desktop after | 58 | 20 | 0 | 0 |

Windows OCR read 19 of 32 rendered labels correctly before the change and 21 afterward, comparing normalized text within each label region. After the change it read 8 of 8 labels at 13 px, 7 at 10 px, 4 at 9 px and 2 at 8 px. The smallest two sizes mix light and dark panels. Tiny text and numbers still need visual confirmation. A trial in-memory OCR helper was blocked by Windows and discarded. The existing Windows bridge processes a temporary local PNG.

The [Windows integration check](engineering-evidence/screen-native.txt) uses two separate Qt test windows. A password field stopped capture before rendering. In the second window JARVIS recognized “Project reference 48217” and checked its pixels. Both targeting paths required a choice for two Preview buttons and identified the right button when qualified. Windows UI Automation invoked only that button. The [desktop shortcut check](engineering-evidence/shortcut-screen.json) opened a visible window from a copy of the installed link using empty disposable settings.

Run these checks from `Jarvis_Upgraded` on Windows. The second command opens and operates its own short-lived test windows. The other commands use isolated test data.

```powershell
python tools/screen_accuracy.py ../engineering-evidence/screen-after.json
python tools/screen_window_smoke.py
python tools/run_tests.py tests -ra -q --tb=short --disable-warnings
```

## Freefall navigation update

The [focused regression run](engineering-evidence/freefall-final.txt) passed 272 tests with six warnings in 34.85 seconds. The run includes navigation grammar, follow-up expiry, selection changes, competing scroll areas, result verification, stop and manual takeover, chat history, the voice pipeline and offline switching. These overlap with the earlier suite. No paid provider was used.

- A [native Windows list](engineering-evidence/freefall-scroll.txt) moved down, advanced a page and moved up. A separate [Qt test application](engineering-evidence/freefall-tabs.txt) selected two successive tabs and handled a zoom button request. The zoom control exposed a button only, so the helper reported the request and the test checked the receiving application independently.
- The Windows tests used disposable windows with synthetic content. A same-process test harness crashed during UI Automation, leaving one test copy. The separate-process test matched the way JARVIS interacts with other applications and passed. Windows control support varies across apps.
- The [desktop shortcut check](engineering-evidence/shortcut-freefall.json) validated the installed target and opened a disposable copy with empty settings in 6.23 seconds. The [preview](engineering-evidence/freefall-panel.png) uses simulated control names.

## Earlier Skydive runs

The Windows Skydive and chat history update passed 1,730 tests in the full isolated run, with one existing skip, 21 warnings and 18 passing subtests. Later focused runs covered follow-up changes to temporary permissions, speech, reply locking and the deletion prompt. No paid provider was used. Counts overlap and should be read separately.

| Stage | Outcome | Evidence |
|---|---|---|
| Original desktop | 1,234 passed, 1 skipped, 242.90 s | [Baseline log](engineering-evidence/desktop-before.txt) |
| New reproduction tests before repair | 28 failed | [Failures](engineering-evidence/regression-before.txt) |
| First combined run | 13 failed, 1,249 passed, 1 skipped | [Compatibility failures](engineering-evidence/desktop-after.txt) |
| Focused compatibility check | 226 passed, 1 skipped | [Focused log](engineering-evidence/compatibility.txt) |
| Additional provider probes before repair | 7 failed | [Provider failures](engineering-evidence/provider-before.txt) |
| Provider and related checks after repair | 164 passed | [Provider log](engineering-evidence/provider-after.txt) |
| Engineering checks during repair | 49 passed before two further tests were added | [Focused log](engineering-evidence/regression-after.txt) |
| Original desktop after engineering repair | 1,285 passed, 1 skipped, 249.80 s | [Repaired log](engineering-evidence/desktop-final.txt) |
| First expanded run with orb | 4 failed, 1,706 passed, 1 skipped | [Initial orb log](engineering-evidence/desktop-orb-first.txt) |
| Orb focused run | 131 passed, 9.33 s | [Orb, legacy skin, file policy, knowledge and engineering](engineering-evidence/desktop-focused-orb.txt) |
| Orb expanded run | 1,710 passed, 1 skipped, 266.04 s | [Orb log](engineering-evidence/desktop-orb.txt) |
| Skydive and history full run | 1,730 passed, 1 skipped, 289.25 s | [Suite](engineering-evidence/skydive-suite.txt) |
| Focused run after final routing and permission changes | 298 passed, 88.29 s | [Features](engineering-evidence/skydive-final.txt) |
| Final UI and speech checks after styling the confirmation | 47 passed, 26.79 s | [UI and voice](engineering-evidence/skydive-ui-final.txt) |

The existing skip in test_straight_quick_screen.py describes a Qt fatal error within pytest. Related voice tests passed, but this particular scenario remains skipped. The runner can report a busy workspace at exit. The full Skydive run left an empty temporary directory. Two earlier interrupted runs left disposable test copies under reports/artifacts.

## Skydive and history acceptance

- [A copied desktop shortcut](engineering-evidence/shortcut-skydive.json) opened the new code with an empty disposable configuration in about seven seconds. The installed link resolved to this checkout.
- [Windows UI Automation](engineering-evidence/skydive-native.txt) ran against a disposable Qt window. Only the test window was approved in the harness. It discovered visible controls, omitted the password field, switched a checkbox on and filled an empty search field without submitting it. Two earlier attempts paused after manual input. This exercise does not establish support for every application.
- Tests used synthetic audio and mock model results. They exercised the real microphone callback, cancellation, approval expiry, changed window and control checks, and the reviewed action flow. Live dictation quality, model responses on a real desktop, and shortcut availability alongside other installed programs remain unmeasured.
- History tests covered two chats with the same name, reopening and continuing one, search through replies, default cancellation, reviewing changes, deletion, restart and restoration from a deliberately damaged synthetic history file. No real chat was deleted.
- [Sidebar](engineering-evidence/skydive-home.png), [reviewed step](engineering-evidence/skydive-panel.png), [settings](engineering-evidence/skydive-settings.png) and [delete confirmation](engineering-evidence/skydive-delete.png) show the native widgets with example data.

## Failure and verification map

The [engineering test file](Jarvis_Upgraded/tests/test_engineering_upgrade.py) contains the inputs, independent assertions and additional boundary cases. All 51 collected engineering cases were included in the final focused and full suites.

| Reproduced problem | Repair and checked outcome |
|---|---|
| Four discussions or negations selected a build | Route questions, hypotheticals and negative requests away from project execution. Verify tool withholding and retain an affirmative build path. |
| Two execution helpers discarded process evidence | Ten cases cover exit 9 with no text, exit 0 with misleading text, silent exit 0, missing executable and timeout for each helper. The structured status and exit evidence match the stubbed process. |
| Empty tool returns produced apparent completion | None and bare booleans retain a lack of verification. Compatible callers receive readable text. |
| Successive edits lost earlier changes | Apply replacements in sequence to staged contents and publish after preflight. Both replacements survive. |
| A new file remained after undo | Record creation and remove the created file and empty directories on undo. Byte-level tests also exercise original line endings, interruption and concurrent edits. |
| Baseline test timeout permitted a change | Keep incomplete verification distinct and avoid committing the tested change. An explicitly unverified edit carries a warning. |
| Four malformed argument cases reached handlers | Validate types, enums, required fields and unknown fields when constrained. Additional tests check nested dependencies and invalid step references. |
| Four malformed evidence cases were accepted | Reject missing or duplicate source identifiers, empty completed summaries and negative usage. |
| Reported usage overran a reservation | Reconcile reported consumption with the parent budget before returning the call. A 12-token result against 10 available is rejected. |
| A timed-out mutation overlapped its successor | Keep the guard until the original handler exits and pass cancellation to cooperative handlers. |
| Six malformed provider payloads could become calls | Reject invalid JSON, prefixed JSON, an array, null, duplicate keys and a nonfinite number. |
| Fallback silently reset the timeout | A mock using six seconds of a ten-second budget leaves four seconds for the next provider. |

The first combined run exposed compatibility problems across shared tool routing, confirmations, task continuation, duplicate prevention, audit logging and peer review. The retained log identifies each failing test. The subsequent full run passed these paths. Tests that exercise common local responses also verify x = 6, a final price of ₹204, a mean of 5, the recursion base case and a Monday revision plan. Limited Hindi, Kannada and mixed-language phrases were checked at the text router.

## Orb and identity acceptance

[Eight new cases](Jarvis_Upgraded/tests/test_orb_chat.py) exercise the actual Qt settings form, saved name after a new window is constructed, blank-name reset, English and Indic names, local identity answers, addressed arithmetic, custom-name return from a specialist, current assistant labels and preservation of historical text. The tests inspect the Live configuration and a mocked reconnect request. Other checks cover a preset switch, minimum window size, Still mode, suggestion insertion, movement, typing dots, streamed content, history and New Chat.

One earlier run compared a constrained label to the full name and failed. The label now stores the full name and exposes it as a tooltip. The animation test advances the Qt transition to its end instead of depending on machine speed. Two Windows policy failures were fixed by recognizing root-relative paths. An existing fixture now writes its Greek text explicitly in UTF-8. All four failing checks passed on rerun. An isolated QUANTUM dispatch check was also intermittent under concurrent load. It passed in the final run. Its underlying timing sensitivity remains unresolved.

Windows shell verification used the installed target and a copy with a synthetic profile. The [recording](engineering-evidence/orb-preview.gif) shows the real widgets with a local answer streamed in batches for demonstration. It does not establish microphone recognition or remote model compliance.

## Compatibility

The protocol retains version 1.0. Senders must provide unique evidence IDs, valid references, summaries for completed work and valid usage values. Code that relied on permissive parsing should handle validation errors explicitly. Legacy text remains supported. A verified outcome requires independent evidence. Existing backup formats cannot always identify every created path. Leave ambiguous legacy recovery for manual comparison. Existing saved names, past messages and alternate visual presets remain available.
