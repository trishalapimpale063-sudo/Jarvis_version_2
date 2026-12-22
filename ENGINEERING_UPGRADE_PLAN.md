# Engineering upgrade plan

The starting revision of the outer repository is 722d8ef449259a987bb86b8ba94e612946c4c72a. The embedded desktop checkout starts at 92fbf4d5bbd252f323cd8303415260791c8f3b3a. Reproduce from Jarvis_Upgraded with `python tools/run_tests.py tests/test_engineering_upgrade.py -q --tb=line`. Before production changes all 28 new cases failed. The baseline log is in engineering-evidence/regression-before.txt.

1. Replace subprocess output heuristics with typed exit evidence, validate tool calls before dispatch, and retain permission checks.
2. Compose file edits in order, journal the original bytes and created paths, serialize competing transactions and recover incomplete verification.
3. Propagate cancellation to cooperating operations and fence unfinished mutations against duplication.
4. Distinguish explanation and execution, answer bounded arithmetic locally and validate evidence identity, numeric usage and budgets.
5. Evaluate the ten native specialists and the coordinator separately with synthetic inputs. Compare the same cases and retain individual outputs, timing and failures.
6. Run the complete isolated desktop suite, review differences, and document compatibility, security boundaries and limitations.

The acceptance criteria and final evidence are tracked in REGRESSION_TEST_REPORT.md, BENCHMARK_RESULTS.md and REMAINING_LIMITATIONS.md. No remote changes, paid calls or dependency installation are authorized.

## Completion record

The original reliability work is recorded in the outer tree at 23594f8 among other changes. The later interface work was tested on the expanded working checkout. The latest Windows run passed 1,710 desktop tests with one pre-existing skip. The frozen intent set passed 30 of 30 cases and the ten specialists passed 300 of 300 deterministic cases. Live service and production readiness checks remain open. API spend was $0.

The installed desktop preference is Voice orb with Low power retained. Use **Customize → Name of the bot → Apply Changes** to rename the assistant. The same form is available under Settings → Customize AI. Clearing the name restores JARVIS. [Watch the local demonstration](engineering-evidence/orb-preview.gif) or view [the landing screen](engineering-evidence/orb-home.png), [name settings](engineering-evidence/orb-settings.png), [renamed home](engineering-evidence/orb-renamed.png), [waiting state](engineering-evidence/orb-waiting.png) and [answer](engineering-evidence/orb-reply.png).

| Report | What to check |
|---|---|
| [Architecture](ARCHITECTURE.md) | Original execution paths, revised boundaries, voice and desktop identity |
| [Baseline audit](BASELINE_AUDIT.md) | Reproduction cases and impact |
| [Regression report](REGRESSION_TEST_REPORT.md) | Failures, verified fixes, UI coverage and compatibility |
| [Specialist matrix](AGENT_CAPABILITY_MATRIX.md) | Per-agent tasks, timings and limits |
| [Benchmarks](BENCHMARK_RESULTS.md) | Common inputs, scoring, misses and untested categories |
| [Performance](PERFORMANCE_REPORT.md) | CPU, memory, timing, one and two workers, Windows startup |
| [Defensive review](SECURITY_REVIEW.md) | Permissions, storage, worker isolation and package review |
| [Change record](CHANGELOG.md) | Source files and reasons for changes |
| [Limitations](REMAINING_LIMITATIONS.md) | Open risks, skipped checks and release assessment |
| [Interview notes](INTERVIEW_NOTES.md) | Design decisions and supporting tests |

## Reproduction from Jarvis_Upgraded

The following PowerShell commands write new evidence under a separate directory. Run the timing measurement on an otherwise idle machine. The desktop tests use tools/run_tests.py to create disposable settings. The shell check requires Windows and the installed desktop shortcut. It launches a redirected copy. The performance harness uses the original host revision and today's installed specialist packages. Inspect per-worker statuses before comparing timings.

```powershell
$out = "../engineering-evidence/recheck"
New-Item -ItemType Directory -Path $out -Force | Out-Null
python tools/engineering_performance.py --out "$out/performance.json"
python tools/engineering_routes.py "$out/routing.json"
python tools/domain_benchmark.py --out "$out/domains.json"
python tools/engineering_integration.py --out "$out/integration.json"
python tools/engineering_native.py "$out/native.json"
python tools/engineering_native.py "$out/native-contracts.json" --contracts
$env:JARVIS_DISABLE_ROUTINES = "1"
python tools/engineering_shortcut.py "$out/shortcut.json"
Remove-Item Env:JARVIS_DISABLE_ROUTINES
python tools/run_tests.py tests/test_engineering_upgrade.py tests/test_claude_skin.py tests/test_orb_chat.py tests/test_safety_layer.py tests/test_knowledge_base.py -q -rs --tb=line --disable-warnings
python -u tools/run_tests.py tests -q -rs --tb=line --disable-warnings *> "$out/desktop.txt"
```

The historical domain and integration runners accept `--baseline 722d8ef449259a987bb86b8ba94e612946c4c72a`. Reproduction of the original paired runs requires the matching reviewed specialist sources and the historical fixtures. The latest NEXUS mismatch is recorded in the performance report. Preserve the original evidence for comparison.
