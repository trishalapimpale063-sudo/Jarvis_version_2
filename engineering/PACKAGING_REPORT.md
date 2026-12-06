# Packaging report (directive §37.1)

## Measured baseline (5 Dec 2026)

| Archive | Bytes | SHA-256 | Built from |
|---|---:|---|---|
| `D:\JARVIS_RELEASE\JARVIS_SOURCE_LITE.zip` | **12,832,622** | `27f1c17093baf2c0dcb3b5895a91279a47cf1563370018437e9d3c9e1904f55a` | The working tree of 4–5 Dec, before today's commits |
| `D:\JARVIS_RELEASE\JARVIS_SOURCE.zip` | 12,832,622 | same | same |

**No ~32 MB archive was found on this PC.** The directive's "approximately 32 MB" figure is the owner's recollection.
The latest measured archive is 12.8 MB.

- Searched: `D:\` to depth 3 for ZIPs of 20–60 MB, and `Downloads`, `Desktop` and `Documents` for `*jarvis*.zip`.
- The earlier 585.6 MB `D:\JARVIS_ECOSYSTEM.zip` (whole folder, including secrets) is in the Recycle Bin.

## Limits

- **Maximum:** 50,000,000 bytes, until the actual upload limit of the intended Claude workflow is verified.
- **Target:** 45,000,000 bytes or less.
- **Today's headroom:** about 32 MB below the target, so there is no size pressure at present.

## Status

| Item | Status |
|---|---|
| Byte-size gate in `package_release.py` | **Added (WP-011).** The `hackerrank` profile already had a 50 MB limit. The default `lite` profile had none and now fails over 50,000,000 B and warns over 45,000,000 B (`size_check()`). The 7 boundary cases in `D:\JARVIS_RELEASE\tests\test_size_gate.py` pass. Not yet exercised in a full rebuild. |
| Rebuild after today's changes | Not done. The archive predates commits `23594f8` and `9095622` and this phase's work. Rebuild at the next release checkpoint. |
| Mandatory content (10 specialists, PRIME, manifests, licences, approved digests) | Included by the allowlist pipeline. Verified on 4–5 Dec: 10/10 fingerprints and 10/10 AVAILABLE from the extracted copy. |
| Developer skills (Graphify, Gravitas, LLM Council) | Not shipped (developer tools). See `SKILL_INTEGRATION_MATRIX.md` for the restore route. |
| Engineering state (`engineering/`) | Small text files; ships with the source. Raw logs under `engineering/evidence/` are a few KB each. |
| Graphify output, OpenJarvis clone | Kept outside the archive; regenerable (`SESSION_HANDOFF.md`) |

## Rebuild and verify (unchanged commands)

```powershell
cd D:\JARVIS_RELEASE
python tools\build_allowlist.py
python package_release.py --profile lite
python verify_release.py --zip JARVIS_SOURCE_LITE.zip --copy-venvs
```

`verify_release.py` sets `PYTHONIOENCODING=utf-8`. Until WP-003 lands, its NEXUS result does not reflect default
Windows settings; see the correction in `VERIFICATION_REPORT.md`.
