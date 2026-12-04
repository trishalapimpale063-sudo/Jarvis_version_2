# Protocol compatibility

**VERIFIED against the installed ATLAS, TITAN and FORGE implementations of protocol 1.0.** Their own compatibility reports identify the ATLAS implementation as the shared reference. No separately named SHARED_CONTRACT package or specification was found in the inspected specialist and JARVIS trees.

| Read-only reference | SHA-256 of schemas.py |
| --- | --- |
| D:\ALTAS\atlas | 8a22ec24abed3c79ea2e9bb15825aac1f382bdb565c80794a979d10d8936d34b |
| D:\TITAN\titan | c234305c40d68d8b3be1a32c4b93f40570fc6a541c8a37764befc9d181b53a3a |
| D:\FORGE\forge | 1b40d6e01a1b9edaddde5e9cc3d1a3ec62f4ff6a526a7df60d11178ebe54512a |

The package carries its own copy of the wire types so it installs independently. Tests compare field order, type annotations, result defaults, serialization order, all six status values and acceptance or rejection of boundary inputs. Each peer's own request and trusted context passed through ORACLE's async entry point. The result survived JSON serialization and reconstruction by that peer's AgentResult. The peer gateway fixtures returned their own ModelReply types and ORACLE consumed their reported usage.

ATLAS's `check_schema(OUTPUT)` accepted both a supported claim bundle and an insufficient-evidence bundle. A finding requires at least one source identifier. An unsupported claim remains in the verification entries and summary. Source objects retain the canonical id, name, date, url, kind and limitation fields. Claim classifications map into the shared passed, failed or qualified check status. A contradicted claim gives a failed check even when the verification task completes successfully.

The discovery manifest preserves the peer manifests' keys and ordering. The project-root and packaged manifests are byte-identical. Research controls use the existing request.context object. The rich report and graph are separate Python/CLI outputs. Every wire delegation suggestion has the three established fields type, agent_id and objective. A suggestion performs no dispatch.

## Reproduce

```powershell
python -B -m unittest discover -s tests -p test_protocol.py -v
```

Place the three specialist roots alongside this project or set `ORACLE_ATLAS_REFERENCE`, `ORACLE_TITAN_REFERENCE` and `ORACLE_FORGE_REFERENCE` to their trusted project roots. The existing ATLAS environment contains the JSON Schema validator needed for the nested output test. Bytecode writes are disabled for peer imports.

**BLOCKED for live JARVIS dispatch.** The orchestrator has not registered or invoked this package in a running session. A future separately released shared contract requires another differential test.
