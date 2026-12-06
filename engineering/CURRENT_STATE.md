# Current state

**Updated:** 5 Dec 2026 (end of session 1).
**Read first next session:** this file, `SESSION_HANDOFF.md`, `TASK_BACKLOG.json`.

## Branch and commit

| Repository | Branch | Base commit | Checkpoint |
|---|---|---|---|
| Outer `D:\JARVIS_ECOSYSTEM` (`Jarvis_version_2`) | `v3/phase0-audit` | `23594f8` | see `git log -1` (local commit, **not pushed**) |
| Desktop `Jarvis_Upgraded` (`Jarvis_version_01`) | `v3/phase0-audit` | `9095622` | see `git -C Jarvis_Upgraded log -1` (local, **not pushed**) |

The same desktop changes are committed in **both** repositories (RISKS R-05).

## Active phase

**Phase 1: correctness and security.** The Phase 0 gate passed, except the OpenJarvis runtime baseline (blocked,
ADR-001).

## Completed (verified)

| Task | What | Evidence |
|---|---|---|
| Phase 0 | Audit, parity matrix, baselines, architecture map, council review, skills matrix | `FEATURE_PARITY_MATRIX.md`, `BASELINE_RESULTS.json`, `ARCHITECTURE_MAP.md`, `DECISIONS.md`, `SKILL_INTEGRATION_MATRIX.md` |
| WP-001 | PRIME CLI fails closed when the local model service is absent | `tests/test_prime_cli_local.py` 8/8; live exit 2; independent review approved |
| WP-002a | Dashboard: revoke ends tokens, closes revoked sockets and clears pending codes; broadcasts skip revoked sockets; downloads confined | `tests/test_dashboard_tokens.py` 6/6 (3 failed before; 2 more added after the review, mutation-checked); independent review: REJECT, then APPROVE (ADR-007) |
| WP-008 | Remote input cannot answer a waiting confirmation (locked by tests; mutation-checked) | `tests/test_remote_confirmation_contract.py` 10/10 (9 behavioural tests, 8 of which fail under the mutation, plus a structural guard: only `ui.py` and `core/brain.py` may call `confirm.resolve`) |
| WP-007 | **Local-only mode** (`ai_mode`): feature refusal, audit-hook backstop, host-side grants; unknown or unreadable settings fail closed. See `LOCAL_AI_GUIDE.md`. | `tests/test_local_only_mode.py` 88/88; 15 mutations each caught; independent review: REJECT, REJECT, then APPROVE (ADR-009); full suite x2: 1,418 passed, 0 failed |

## Latest test results

| Suite | Result | Evidence |
|---|---|---|
| Desktop, after WP-001 and WP-002a | **1,316 passed, 1 skipped, 0 failed** (200 s) | `evidence/checkpoint-1-desktop-suite.txt` |
| WP-008 (added after that run) | 10 passed (targeted) | console output, this session |
| Specialists (in place, default environment) | 667 ran: 649 passed, 11 skipped, **NEXUS 4 failures + 3 errors** (WP-003) | `evidence/baseline/specialist-suites.json` |
| Specialist health and fingerprints | 10/10 AVAILABLE; 10/10 match | `evidence/baseline/` |

The specialist packages were not changed this session.

## Known failures

- **NEXUS CLI under default Windows encoding** (WP-003). It waits for the owner to approve the digest.
- `test_redesigned_ui.py` intermittent exit crash (WP-009). **Reproduced today in 4 of 11 isolated runs**, always after its 9 tests passed. Not seen in either full-suite run.

## Blockers (owner decisions)

1. **WP-002b:** make the phone dashboard start only when Remote Control is pressed (recommended), and refuse on
   Public networks?
2. **WP-019:** policy for irreversible actions requested from the phone, given that confirmations are off by default.
3. **WP-003:** approve re-approving the NEXUS digest after reviewing a one-file diff.
4. **WP-006:** which repository is canonical for the desktop code.
5. **Downloads and installs:** a clean venv (WP-005), the OpenJarvis runtime comparison, and benchmark datasets.
6. **Push:** nothing from this branch is pushed.

## Modified components (this session)

- `Jarvis_Upgraded/core/prime/cli.py`
- `Jarvis_Upgraded/dashboard/server.py`
- `D:\JARVIS_RELEASE\package_release.py` (WP-011 size gate) and `D:\JARVIS_RELEASE\tests\test_size_gate.py`
- New tests: `tests/test_prime_cli_local.py`, `tests/test_dashboard_tokens.py`,
  `tests/test_remote_confirmation_contract.py`
- `engineering/` (new)
- Outside the repositories: `D:\JARVIS_RELEASE\VERIFICATION_REPORT.md` (correction note)

## Verification of the pushed checkpoint (6 Dec 2026)

Command, run from `Jarvis_Upgraded`: `python tools/run_tests.py tests -q -p no:randomly -p no:cacheprovider`

- **Checkpoint-4 run 1, on the committed code: 1,330 passed, 1 skipped, 0 failed, exit 0**
  (`evidence/checkpoint-4-run1.txt`). It ran past test #896, which aborted in 4 of 5 runs before the two dashboard
  tests were replaced (ADR-008).
- **Runs 2 and 3 (finished after the push): 1,330 passed, 1 skipped, 0 failed, exit 0, each.** That makes 3 clean
  full runs out of 3 on the pushed code (`evidence/checkpoint-4-run2.txt`, `checkpoint-4-run3.txt`). A first
  attempt at run 2 was cut off at 54% when the background job was stopped overnight. That was not a test failure: the
  process ended without a crash marker.

The checkpoint was pushed to GitHub at the owner's request on 6 Dec 2026.

## Latest full-suite result

WP-007 final code: **1,418 passed, 1 skipped, 0 failed**, twice (`evidence/wp007-final-run1.txt`, `wp007-final-run2.txt`). The fragile Qt test (#896–928, WP-009) did not abort in these runs or the two before them.

## Next recommended action

1. WP-007b, local-only follow-ups: a settings-UI toggle first (see `TASK_BACKLOG.json`).
2. Owner decisions, in this order: WP-002b (dashboard on demand), WP-019 (phone actions policy), WP-003 (NEXUS digest), WP-006 (canonical repo).
3. WP-004 (provider keys into the DPAPI vault).
