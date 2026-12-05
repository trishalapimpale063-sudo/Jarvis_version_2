# Engineering upgrade plan

The starting revision of the outer repository is 722d8ef449259a987bb86b8ba94e612946c4c72a. The embedded desktop checkout starts at 92fbf4d5bbd252f323cd8303415260791c8f3b3a. Reproduce from Jarvis_Upgraded with `python tools/run_tests.py tests/test_engineering_upgrade.py -q --tb=line`. Before production changes all 28 new cases failed. The baseline log is in engineering-evidence/regression-before.txt.

1. Replace subprocess output heuristics with typed exit evidence, validate tool calls before dispatch, and retain permission checks.
2. Compose file edits in order, journal the original bytes and created paths, serialize competing transactions and recover incomplete verification.
3. Propagate cancellation to cooperating operations and fence unfinished mutations against duplication.
4. Distinguish explanation and execution, answer bounded arithmetic locally and validate evidence identity, numeric usage and budgets.
5. Evaluate the ten native specialists and the coordinator separately with synthetic inputs. Compare the same cases and retain individual outputs, timing and failures.
6. Run the complete isolated desktop suite, review differences, and document compatibility, security boundaries and limitations.

The acceptance criteria and final evidence are tracked in REGRESSION_TEST_REPORT.md, BENCHMARK_RESULTS.md and REMAINING_LIMITATIONS.md. No remote changes, paid calls or dependency installation are authorized.
