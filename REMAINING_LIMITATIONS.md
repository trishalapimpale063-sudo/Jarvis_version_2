# Remaining limitations and release assessment

**Suitable for local evaluation. Production readiness is unproven.** The Windows desktop, local answers, specialist workers and isolated integration checks have substantial automated coverage. Real accounts, live speech, external side effects and long-running workflows have different failure modes.

## Desktop and voice

- The new appearance is a native Qt interpretation of the supplied motion reference. Fonts, DPI, desktop controls, window dimensions and the selected animation speed affect the result. The installed device retains Low power. Still disables motion. The name is applied to the assistant identity and visible app controls. Saved transcripts, installed shortcut names, product identifiers, named specialists and the trained wake phrase retain their original meaning.
- The offline wake detector recognizes “Hey Jarvis”. Changing the conversational name does not train a new wake detector. A Live session refresh uses updated instructions, but no microphone, real-time provider, speaker loopback or remote reconnect was exercised. The preview uses a real local answer and synthetic streaming delays.
- The Windows shell smoke test checks the target and starts a redirected copy. It does not exercise a logged-in desktop profile. A pre-existing quick-screen pytest case that can abort Qt remains skipped. A QUANTUM dispatch check failed in a concurrent run and subsequently passed. Investigate controlled repetition under load before relying on its timing.
- The visual history uses the existing conversation store. New Chat resets the current view when a new turn starts. It does not erase previous conversations or establish a separate private memory store.

## Reliability and safety

- Legacy free-text tools still use a compatibility parser. Short-lived approvals do not isolate an approved program from the user's operating system. A thread that ignores cancellation can keep running. The in-process guard cannot undo an action already performed by another program.
- Journals support tested interruption and conflict cases. Uncooperative external writers, storage failure, abrupt loss of power and legacy backups without creation records can require manual review. Keep project backups protected.
- Host checks constrain worker messages and permissions. The Windows job does not provide a complete operating-system sandbox. File grants and path checks are defense in depth. A complete review of path aliases, external process access, third-party plugin behavior and inherited dependencies remains open. No real credential stores were migrated.
- A package mismatch should be reviewed before updating its approved digest. The baseline host refused the newer NEXUS package in the latest comparison. The original compatible-pair results are retained separately.

## Evidence gaps

- The 30 intent examples are known to development. A fresh, independently labeled holdout covering diverse phrasing, multilingual speech and recognition errors is needed for a general routing accuracy claim.
- Each specialist was tested on bounded examples. Native assertions and 300 repeated deterministic inputs cannot establish open-ended teaching, factual retrieval, creative quality or decision quality. No live model performance or paid-provider latency was measured.
- Five native checks were skipped, including a Windows symlink case, an optional PDF path and optional contract validators. The aggregate native log does not preserve a separate skip reason for every nested test. No optional dependencies were installed.
- The benchmark files contain detailed records for the designed cases. The historical full pytest logs are summaries. Those runs lack per-test input, actual output and timing records for all legacy passes. Three performance samples per scenario do not establish p95 reliability, battery life, memory stability or behavior under sustained load.
- The checkout evolved between engineering work and the UI change. Final desktop tests include other local changes. Do not attribute every metric difference to the animation or identity update.
