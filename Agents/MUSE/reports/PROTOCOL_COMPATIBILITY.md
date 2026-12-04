# Protocol compatibility

**VERIFIED against local specialist implementations.** The inspected specialist reports identify ATLAS as the finalized reference for protocol 1.0. A separate SHARED_CONTRACT package was unavailable in the inspected locations. The actual ATLAS implementation lives under `D:\ALTAS\atlas`. The other six local references are TITAN, FORGE, ORACLE, NEXUS, ATHENA and QUANTUM.

The differential suite imports the reference schemas under private package names with bytecode writes disabled. It compares statuses, request field order, result defaults, discovery keys and accepted/rejected request mutations. Genuine peer request and context instances run through MUSE; each peer's AgentResult reconstructs the JSON response. ATLAS's actual validator accepts the nested result collections. TITAN's next-step validator accepts MUSE's recommendations. An actual ATLAS mock gateway supplied 13 input tokens and 8 output tokens, which MUSE reported.

| Content | Existing envelope location |
|---|---|
| Design or validated tool result | calculations[].inputs, with tool name and basis |
| Human-readable rationale and critique | findings[].text with source IDs |
| Limitations and outstanding brief inputs | limitations and assumptions |
| Next specialist | suggested_next_steps entries of type delegation_suggestion |
| Provider and runtime measurements | usage |
| Artifact | Scoped ref, format, size and SHA-256 within the tool payload |

The two copies of agent.json have matching content and the available tools match the registry. Invalid requests, denied authority, missing inputs, partial results and cancellation preserve the shared status vocabulary. The integration suite uses the result order found in ATLAS.

Reproduce with the [contract tests](../tests/test_contract.py). Set MUSE_ATLAS_REFERENCE or the corresponding MUSE_<AGENT>_REFERENCE to a peer's package directory when installed elsewhere. MUSE_HUB_REFERENCE can point to the directory containing visual_spec.py. Missing references are reported as skipped in that environment. No references were skipped in the recorded run.

**PARTIAL for deployment.** Peer compatibility and the native Visual Hub parser were exercised. Host discovery, dispatch, result merging, event binding and production authorization remain integration work.
