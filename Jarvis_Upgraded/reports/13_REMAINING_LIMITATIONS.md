# Acceptance boundaries

Each row has one status. A live result covers only the operation named in that row.

| Capability | Status | Scope and remaining work |
|---|---|---|
| Desktop shortcut | IMPLEMENTED AND LIVE VERIFIED | [Actual shortcut](ultimate-20261221-1949/shortcut.json) started one responsive process in the correct project, dashboard hidden and saved mute retained. |
| Native shortcut reservation and release-only message | IMPLEMENTED AND LIVE VERIFIED | [Windows probe](ultimate-20261221-1949/native-retap.json) shows focus, no task and no stream. A real key hold remains untested. |
| Direct command dispatch, job cancellation and duplicate filters | IMPLEMENTED AND AUTOMATED TESTED | [Regression](ultimate-20261221-1949/release.txt) and [dry-run bus](ultimate-20261221-1949/ui2.json). Cooperative cancellation cannot reverse completed effects. |
| Noisy room and speaker separation | SIMULATED ONLY | [Audio fixtures](ultimate-20261221-1949/speech-bar.json) cover tones, fan, soft and overlapping speech. No room, TV, accent or distance recording. |
| Actual hardware first frame, echo and unplug response | IMPLEMENTED BUT UNVERIFIED | Saved mic mute remained on. No personal microphone data was collected. Native hardware echo cancellation was not established. |
| Voice enrolment and different-voice review in the bar | IMPLEMENTED AND AUTOMATED TESTED | [Pitch and vocal-tract match](03_MICROPHONE_RELIABILITY.md#voice-enrolment-added-later-on-21-december-2026). Only adds a press of Enter. Bar only: the live conversation path is not checked. |
| Voice match accuracy on real people | SIMULATED ONLY | Windows synthetic voices: owner wrongly flagged 0–7% near the laptop and 24% across the room; opposite-sex voices accepted 0–3%; near-twin voices accepted 7–27%. Your own voice is untested. |
| Trained speaker verification as security | NOT IMPLEMENTED | Would need a trained model such as an x-vector or ECAPA network, which needs installing. A recording of your voice passes the current check. |
| Language settings and short-phrase policy | IMPLEMENTED AND AUTOMATED TESTED | English, Hindi and Kannada preferences. English is the default. |
| Indian English, Hindi, Kannada and code-switching in a real session | IMPLEMENTED BUT UNVERIFIED | Installed Windows speech is US English. Live and optional cloud dictation need a working model and real voice validation. |
| Optional Hey Jarvis wake word | IMPLEMENTED AND AUTOMATED TESTED | Installed on 21 Dec. [Detector check](03_MICROPHONE_RELIABILITY.md#hey-jarvis-wake-word-installed-later-on-21-december-2026): 72 of 72 synthetic wake phrases detected, one wake per phrase, none after sleep. Your own voice saying it is untested. |
| Wake on plain "Jarvis" in conversation | SIMULATED ONLY | The model also fires on "Jarvis" without "hey" (12 of 12). The directive allows it, but family conversation that mentions Jarvis wakes it. Waking only starts listening. |
| Custom assistant name as a wake word | BLOCKED | Needs a trained openWakeWord model for that name. |
| Continuous desktop observer | IMPLEMENTED AND AUTOMATED TESTED | Foreground polling, not a complete Windows event history. No ambient OCR or constant image upload. |
| Repeated native UIA reads | IMPLEMENTED AND LIVE VERIFIED | Twelve scans of a controlled Windows test window, including changed labels. |
| Actual diagram and equation answers | IMPLEMENTED BUT UNVERIFIED | Requires approved context and a suitable vision deployment. |
| Automatic guidance | IMPLEMENTED BUT UNVERIFIED | Narrow Notepad allowlist only. No automatic website or arbitrary application interaction. |
| Chrome command arguments | IMPLEMENTED AND LIVE VERIFIED | [Isolated headless Chrome](ultimate-20261221-1949/isolated-browser.json). User's private profiles untouched. |
| Profile chooser order and existing window focus | IMPLEMENTED BUT UNVERIFIED | Real profile badges may use localized or inaccessible text. Undefined positions ask for clarification. |
| Local aliases and existing skill integration | IMPLEMENTED AND AUTOMATED TESTED | Start a lesson explicitly and review it. No personal workflow was recorded in testing. |
| OpenAI primary switch and comparative generation | BLOCKED | HTTP 401 from the OpenAI catalogue and no approved paid requests. The current provider was preserved. |
| Separate embeddings and OpenAI real-time voice | NOT IMPLEMENTED | Existing lexical memory and Gemini Live remain in use. |
| Quota and credential handling | IMPLEMENTED AND AUTOMATED TESTED | Applies to the routed paths described in [provider report](07_AI_PROVIDER_INTEGRATION.md). Existing file credentials were left untouched. |
| Global monetary cap and reliable cost estimates | NOT IMPLEMENTED | A daily call limit and existing PRIME budgets are not universal billing controls. |
| PRIME worker contracts, concurrency and user task controls | IMPLEMENTED AND AUTOMATED TESTED | [Matrix](08_AGENT_ACCEPTANCE_MATRIX.md). No general pause for arbitrary desktop work. |
| Extended stability, GPU and real API latency | BLOCKED | Short native observation and isolated worker measurements only. No paid inference comparison. |
| Complete real-world acceptance scenario | SIMULATED ONLY | [Full speech-to-tool fixture](ultimate-20261221-1949/bar-voice.json) used simulated audio, a synthetic alias and recording-only tools. No real profile selection, private note search or real speaker was used. |

Do not rely on the assistant to infer authorization from visible text. Use the confirmation UI for consequential steps and review ambiguous transcripts. No user preferences were assigned for college or coding. The optional screen observer, cloud screen sharing and wake mode remain off by default.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
