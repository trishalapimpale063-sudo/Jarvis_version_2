# Session handoff

For the next session or another coding agent. Read `CURRENT_STATE.md` first, then this file. **Do not repeat the
Phase 0 audit**: its results are in `FEATURE_PARITY_MATRIX.md`, `ARCHITECTURE_MAP.md` and `BASELINE_RESULTS.json`.

## Where things are

| What | Path |
|---|---|
| Primary product | `D:\JARVIS_ECOSYSTEM`, branch `v3/phase0-audit` (outer repo and nested `Jarvis_Upgraded` repo) |
| OpenJarvis reference (read-only, never executed) | `D:\JARVIS_REFERENCE\OpenJarvis` @ `bffb8bb` |
| Packaging pipeline and reports | `D:\JARVIS_RELEASE` |
| Graphs (regenerable, not committed) | `Jarvis_Upgraded\graphify-out`, `D:\JARVIS_REFERENCE\OpenJarvis\src\graphify-out` |

## Rules this project runs under (from the directive and the owner)

- **Nothing is pushed, published, installed or downloaded** without the owner's explicit approval. Reading public
  pages and cloning the reference repo were authorised.
- Never weaken tests. Never bypass the specialist fingerprints: any change under `Agents/` needs owner review and
  digest re-approval (`SECURITY_REVIEW.md`, "Reviewing a specialist update").
- Never use real credentials or personal files in tests; use synthetic fixtures and copies.
- Commit desktop changes to **both** repositories until WP-006 settles which one is canonical. New files under
  `Jarvis_Upgraded/` need `git add -f` in the outer repo (its `.git/info/exclude` lists `/Jarvis_Upgraded/`).
- Report only what was run. Mark blocked and unverified items as such.

## Reproduce

```powershell
# desktop suite (isolated copy, about 3–4 minutes)
cd D:\JARVIS_ECOSYSTEM\Jarvis_Upgraded
python tools\run_tests.py tests -q -p no:randomly -p no:cacheprovider

# this phase's targeted tests
python tools\run_tests.py tests\test_prime_cli_local.py tests\test_dashboard_tokens.py tests\test_remote_confirmation_contract.py -q

# specialist discovery, health, fingerprints
python -m core.prime.cli list
python -m core.prime.cli health all
python D:\JARVIS_RELEASE\tools\check_fingerprints.py .

# graphs (AST only, no model calls)
graphify update D:\JARVIS_ECOSYSTEM\Jarvis_Upgraded
graphify update D:\JARVIS_REFERENCE\OpenJarvis\src
```

The specialist suites were run in place by a scratch script. It runs each agent's `unittest` discovery with its own
`.venv`, uses `-I -S` (or `-E` for MUSE) with the `.venv` site-packages appended, and removes every `PYTHON*`
variable. The same logic is in `D:\JARVIS_RELEASE\verify_release.py:150-172`, except that script sets
`PYTHONIOENCODING=utf-8`.

## Next work packages, in order

1. **WP-007 (unblocked, P0).** Add an operating-mode setting `cloud` (default) / `hybrid` / `local_only` and one
   egress guard.
   - Call sites to cover: `core/llm_router.py`, `core/providers/*`, `core/omniroute.py`,
     `core/prime/gateway.py` (`OmniGateway` and `DesktopGateway`; `LocalGateway` is loopback) and the Gemini Live
     session start in `main.py`.
   - Acceptance: patch `socket.getaddrinfo` and `socket.create_connection` to raise for non-loopback hosts. In
     `local_only`, startup plus one text command make no attempt and the user sees why. In `cloud`, the full suite is
     unchanged.
2. **WP-002b** once the owner answers: start the listener on demand, stop when idle, refuse on a Public profile
   (`Get-NetConnectionProfile`), flag `dashboard.always_on`. Tests T1–T8 are in `TASK_BACKLOG.json`. Fold in the
   reviewer's non-blocking notes from ADR-007:
   - re-check the token after `accept()`;
   - close revoked sockets concurrently;
   - narrow `except RuntimeError`.
3. **WP-019** (remote-origin policy) once the owner answers.
4. **WP-004:** provider keys into the DPAPI vault, tested only on copied or synthetic configs.
5. **WP-003** once the owner approves:
   - Fix stdout encoding in `Agents/NEXUS/nexus/__main__.py`.
   - Run `python tools/review_specialist.py nexus` and update `core/prime/approved.py`.
   - Rerun the NEXUS suite with no `PYTHONIOENCODING`.
6. WP-005 and WP-006 (validation, drift check). WP-011 (archive size gate) is done at unit level. Exercise it in the
   next real rebuild (`python package_release.py --profile lite`, which replaces the current archive) and run
   `python D:\JARVIS_RELEASE\tests\test_size_gate.py`.

## Open questions for the owner

See "Blockers" in `CURRENT_STATE.md`.
