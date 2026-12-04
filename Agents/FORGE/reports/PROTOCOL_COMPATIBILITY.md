# Protocol compatibility

**Verified against the installed ATLAS and TITAN protocol 1.0 implementations.** TITAN identifies the local ATLAS schema as its finalized reference. No separate SHARED_CONTRACT distribution was found among the supplied and identified project references. A live JARVIS registry or dispatch test remains outstanding.

| Read-only reference file | SHA-256 at verification |
| --- | --- |
| `D:\ALTAS\atlas\schemas.py` | `8a22ec24abed3c79ea2e9bb15825aac1f382bdb565c80794a979d10d8936d34b` |
| `D:\TITAN\titan\schemas.py` | `c234305c40d68d8b3be1a32c4b93f40570fc6a541c8a37764befc9d181b53a3a` |

The FORGE wire classes adapt the specialist reference and use `forge` as the recipient. FORGE-specific mode, workspace, approval and execution settings are trusted host fields. They do not add top-level wire fields.

## Checks performed

- Compared ordered request fields, ordered result fields, result defaults, usage shape and all six status values against both modules.
- Compared 18 accepted and rejected envelope cases per reference, normalizing only specialist identity. Cases include defaults, boundary lengths, budgets, malformed types and unknown fields.
- Passed a foreign TaskRequest and trusted foreign ExecutionContext through the actual asynchronous FORGE entry point. Serialized the result to JSON, reconstructed the peer AgentResult and compared its output.
- Compared ATLAS ModelRequest and ModelReply fields. Injected ATLAS's own mock gateway with an ATLAS reply and verified consumption of its content and reported 13 input and 8 output tokens.
- Checked the discovery document in the package against the project-root manifest and the live tool registry.

## Reproduce on Windows

```powershell
$env:FORGE_ATLAS_REFERENCE = "D:\ALTAS\atlas"
$env:FORGE_TITAN_REFERENCE = "D:\TITAN\titan"
python -B -m unittest discover -s tests -p test_contract.py -v
```

Set these only to trusted reference directories. Tests skip unavailable optional references and do not count skipped comparisons as successful interoperability checks. The gateway test uses a fixture. Live model access, JARVIS UI interaction, and behavior of any future independently published contract are separate integration checks.
