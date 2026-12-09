# Engineering changelog

## 6 Dec 2026 · Stage 1: specialist integrity check and basic CI (branch `stage1/specialist-integrity-ci`)

**Correction (9 Dec 2026).** The CI workflow below was written on 6 Dec but could not be pushed until 9 Dec. Its first
runs on GitHub then failed on fresh runners in three jobs. They had passed only on this PC:

- **QUANTUM, on Ubuntu and Windows, 4 failures.**
  - Two plugin tests needed QUANTUM's own `.venv`. They now skip with that reason, and a new test covers the "not installed" reply.
  - The RAM-limit test needed `psutil`, which is now in the `test` extra.
  - A test pinned scikit-learn to "1.9". It now compares with the installed version.
  - QUANTUM's digest was re-approved; only QUANTUM changed.
- **MUSE, on Windows, 1 failure.** A golden HTML file was checked out with CRLF line endings. A root `.gitattributes` now keeps it LF; this fails the same way in any fresh Windows clone.

"Passes on Ubuntu and Windows" was therefore claimed before it had been observed.

**Fixed**

- **Specialist digests work on fresh clones** (Windows and Linux). The fingerprint covers the approved, git-tracked
  file list with text normalised to LF; an extra or missing file is still refused. `approved.py` regenerated with the
  new `Jarvis_Upgraded/tools/update_digests.py`. See ADR-010.
- **NEXUS CLI** reads and writes UTF-8, so redirected output no longer crashes on Windows (7 test failures).
- **FORGE:** pytest collects `tests/` only, never the deliberately broken `examples/calculator`.
- **MUSE / QUANTUM:** tests that need Pillow or openpyxl skip with a reason when missing. Each package gains a `test`
  extra.
- **ORACLE:** the PDF test checks the worker's isolated interpreter before running.

**Added**

- `tests/test_specialist_digests.py`: all 10 verify on a fresh copy of tracked files; the safety properties are
  mutation-checked.
- `.github/workflows/ci.yml`: the 10 specialist suites plus the digest check and `ruff` syntax lint, on ubuntu-latest
  and windows-latest, Python 3.13.

**Recorded for later:** FORGE stale-bytecode bug after same-length patches; MUSE contract test with a wrong peer path.

## 6 Dec 2026 · WP-007: local-only mode

**Added**

- `ai_mode` setting with `cloud` (default, unchanged behaviour) and `local_only`, in `Jarvis_Upgraded/core/egress.py`.
- In `local_only`:
  - internet tools, cloud models, OmniRoute, cloud voice, the phone dashboard, JARVIS Anywhere, specialist online research, browser and app-link hand-offs, and downloads are refused with a reason;
  - Ollama on loopback keeps working;
  - unknown or unreadable settings fail closed.
- `tests/test_local_only_mode.py` (88 tests, no network use) and `engineering/LOCAL_AI_GUIDE.md`.

**Review.** Independent review: REJECT, REJECT, then APPROVE. Four leaks found in the first design and one wrong tool name in the second were fixed. See ADR-009.

## 5 Dec 2026 · Phase 0 complete, Phase 1 started (branch `v3/phase0-audit` in both repositories)

**Added**

- `engineering/`: persistent state (this folder), baseline evidence, parity matrix, council record.
- `Jarvis_Upgraded/tests/test_prime_cli_local.py`: WP-001 acceptance tests (8).
- `Jarvis_Upgraded/tests/test_dashboard_tokens.py`: WP-002a acceptance tests (6).
- `Jarvis_Upgraded/tests/test_remote_confirmation_contract.py`: WP-008, which locks the rule that phone input can never
  answer a confirmation waiting on the PC (10 tests: 9 mutation-checked, plus a structural guard).

**Fixed**

- **WP-001.** `python -m core.prime.cli ask --local-model` no longer prints a traceback when the local model service
  is absent or malformed. It prints one line and exits 2 (`core/prime/cli.py`).
- **WP-002a.** Phone dashboard (`dashboard/server.py`):
  - `POST /api/revoke-devices` now also ends every other bearer token;
  - open `/ws` and `/ws/phone-audio` sockets with a revoked token are closed at once, and broadcasts skip them (independent
    review found the first version only checked the sending path);
  - pending pairing codes are cleared;
  - `GET /uploads/{name}` can no longer serve files outside the uploads folder (drive-relative names such as
    `D:main.py` used to escape).

- **WP-011.** `D:\JARVIS_RELEASE\package_release.py`: the default `lite` archive now fails over 50,000,000 B and
  warns over 45,000,000 B (previously only the `hackerrank` profile had a limit).

**Corrected**

- `D:\JARVIS_RELEASE\VERIFICATION_REPORT.md`: the specialist pass rate held only with `PYTHONIOENCODING=utf-8`; NEXUS
  fails under default Windows settings (WP-003).

**Unchanged on purpose**

- Phone pairing, QR login and the device-login key echo, which encrypted reconnects need (ADR-006).
- All ten specialist packages and their approved digests.
