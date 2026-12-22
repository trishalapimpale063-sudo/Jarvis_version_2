# Current state

**Updated:** 9 Dec 2026.
**Read first next session:** this file, `TASK_BACKLOG.json`, `DECISIONS.md` (ADR-010 to ADR-014) and `ORCHESTRATE.md`.

## Branches (outer repository `D:\JARVIS_ECOSYSTEM`, GitHub `Jarvis_version_2`)

The branches are stacked. Each one starts from the one above it.

| Branch | Holds | Pushed? |
|---|---|---|
| `v3/phase0-audit` | Phase 0, WP-001, WP-002a, WP-008, WP-011, WP-007 | **Yes** (6 Dec 2026) |
| `stage1/specialist-integrity-ci` | Stage 1: fingerprints over git-tracked files, CI workflow (ADR-010) | No. Needs the GitHub `workflow` scope. |
| `feature/ultimate-real-use` | Ultimate features (ADR-012) and routing repair (ADR-011) | No (same reason) |
| `feature/llm-council` | LLM Council (ADR-013) and Orchestrate preparation (ADR-014) | No (same reason) |

The nested desktop repository (`Jarvis_Upgraded/.git`, `Jarvis_version_01`) has not received the work after WP-007 (RISKS R-05, WP-006).

## Completed since 6 Dec 2026

| Task | Evidence |
|---|---|
| Stage 1 (WP-003, WP-020 records) | ADR-010; 10/10 fingerprints on fresh clones |
| WP-022 Ultimate real use and routing | ADR-011, ADR-012; held-out dead-end replies 18 → 0, false specialist 2 → 0 |
| WP-025 LLM Council | ADR-013; `tests/test_council.py`; independent review (see ADR-013) |
| WP-027 Orchestrate preparation | ADR-014; `ORCHESTRATE.md`, `orchestrate_ledger.json`, `competition/` |

## Latest results

| Suite | Result |
|---|---|
| Desktop, full (`python tools/run_tests.py tests -q -p no:cacheprovider`) | **1,601 passed, 1 skipped, 0 failed** (final code, 9 Dec) |
| `tests/test_council.py` and `tests/test_council_hardening.py` | 92 passed; 44 mutants checked |
| `competition/tests` (`PYTHONPATH=Jarvis_Upgraded/.test-deps python -m pytest competition/tests`) | 39 passed; 15 gates mutation-checked |
| `tools/ultimate_ui_check.py` | 19/19 |
| Full source archive (`package_release.py --profile lite`, built in a scratch folder) | **13,058,789 B**, 1,094 files, all checks passed, on `feature/llm-council` at `35e7f8d` (SHA-256 `f874d59e…bdadd`) |

## Known issues

- `test_redesigned_ui.py` can crash on exit, intermittently (WP-009). Not seen in the full runs this week.
- The specialists answer few free-text requests without files or a model (WP-023, WP-024).

## Blockers (owner)

1. **Push:** run `gh auth refresh -h github.com -s workflow` and approve the code in the browser. Then the stacked branches can be pushed and their pull requests opened.
2. **One live LLM Council run** (WP-026): 7 paid model calls.
3. **Orchestrate:**
   - confirm eligibility;
   - optionally send the reuse question (`ORCHESTRATE.md` D3);
   - supply the challenge email on 12 Dec.
4. **Earlier decisions:**
   - WP-002b: phone dashboard on demand;
   - WP-019: phone actions policy;
   - WP-006: canonical repository;
   - installs for WP-005 and the OpenJarvis runtime comparison.

## Next recommended action

1. After the push permission: push, open the pull requests and watch CI.
2. **Before 12 Dec:** a practice run of `competition/orchestrate_check.py` on a small self-made sample submission. Practice only; it is never submitted.
3. **12 Dec, 18:00 IST:** challenge intake following `ORCHESTRATE.md` §8.
