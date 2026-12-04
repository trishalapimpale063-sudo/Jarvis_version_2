# Protocol compatibility

**VERIFIED against the nine installed specialist implementations for protocol 1.0.** The peer projects identify ATLAS at `D:\ALTAS\atlas` as the reference implementation. The inspected locations contained no separate SHARED_CONTRACT distribution. The CHRONOS adapter reuses the reference envelope and the peer-compatible provider shape.

The differential suite imports ATLAS, TITAN, FORGE, ORACLE, NEXUS, ATHENA, QUANTUM, MUSE and SENTINEL with bytecode writes disabled. For each peer it compares request fields, result defaults, status vocabulary, discovery keys and the outcome of 12 valid or invalid request variations. Actual peer request and context objects pass through CHRONOS. Each peer’s result type reconstructs the serialized response. ATLAS’s nested output validator and TITAN’s next-step validator accept the corresponding output. An ATLAS mock gateway reported 13 input tokens and 8 output tokens through the CHRONOS adapter.

| CHRONOS content | Canonical location |
|---|---|
| Project, DAG, assignments and proposed schedule | `calculations[].inputs` |
| Project state, checkpoints and progress events | Mode-specific data under the same calculation input object |
| Specialist handoff | `suggested_next_steps[]` with type delegation_suggestion |
| Findings and provenance | `findings[].source_ids`, `sources[]` |
| Agent checks and model usage | `verification[]`, `usage` |
| Operator review requirement | `requires_confirmation` |

Reproduce with `python -B -m unittest -v tests.test_protocol` and the contract-tests extra. `CHRONOS_REFERENCE_ROOT` can point to the directory containing the nine projects. Missing peers or nested validators produce explicit skips. Production discovery, event delivery and live model routing remain unverified.

