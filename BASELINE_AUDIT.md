# Baseline audit

The outer checkout started at 722d8ef449259a987bb86b8ba94e612946c4c72a, the main revision confirmed against the supplied repository. Jarvis_Upgraded also has its own local Git metadata at 92fbf4d5bbd252f323cd8303415260791c8f3b3a. Desktop sources are normal files in the outer Git tree. The ten native packages are its siblings under Agents. ATLAS is stored in ALTAS.

The isolated desktop suite at the starting revision recorded 1,234 passes, one skip and 18 passing subtests in 242.90 seconds. The new acceptance probes were added before editing the corresponding production paths. All 28 initially failed. A separate probe established seven failures in the original provider parser and fallback budget. These counts describe different test suites.

| Area | Reproduction or source finding | Consequence |
|---|---|---|
| Generated programs | Stub a subprocess with exit status 9 and empty streams. Both helpers discarded the exit code. A zero exit printing “failed requests: 0” was also misclassified. | Repair and completion decisions depended on the program's prose. |
| Empty tool response | Return None from a legacy tool. | Several layers supplied a success sentence without evidence. |
| Workspace editing | Replace two independent strings in one file. Create a nested file and undo it. Report a test timeout for baseline verification. | An edit disappeared, created content survived undo, or an unverified change was retained. |
| Task cancellation | Hold the first mutation after its deadline and submit another to the same tool. | The second worker entered the handler before the original finished. |
| Argument validation | Send a boolean or invalid string as an integer, send a value outside an enum, or add an unexpected field. | The handler received invalid input. |
| Project intent | Ask how to build a website, negate a dashboard build, ask what a detailed report is, or describe a hypothetical web app. | A mention of a deliverable entered the project classifier. |
| Protocol | Supply duplicate or missing source IDs, an empty completed summary, or negative token usage. | These responses passed host parsing. |
| Budget | Reserve eight output tokens and report twelve against a total allowance of ten. | The current call returned even after reconciliation exceeded its budget. |
| Provider wire and fallback | Return malformed JSON, an array, duplicate keys or a nonfinite value in tool arguments. Spend six of ten seconds on the first mocked provider. | Invalid arguments became executable objects. The fallback received another ten seconds. |

The architecture audit also found overlapping classification in voice and registered tools, manual protocol adapters in the worker, and extra trust requirements for legacy backups and private plugins. These are documented in SECURITY_REVIEW.md and REMAINING_LIMITATIONS.md.

The source material included the desktop, ten specialist entry points and manifests, native tool registries, routing, providers, permissions, project and task engines, protocol deserialization, memory and recovery. Runtime evidence comes from synthetic files, offline workers, disposable desktop configurations and mocked provider replies. No credential values or personal files were used as test input.

Evidence files are engineering-evidence/desktop-before.txt, regression-before.txt, provider-before.txt, domains-before.json and routing-before.json. Reproduction commands are in ENGINEERING_UPGRADE_PLAN.md.
