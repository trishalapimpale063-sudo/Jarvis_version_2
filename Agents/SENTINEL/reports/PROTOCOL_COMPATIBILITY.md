# Protocol compatibility

**VERIFIED against the eight installed specialist implementations on Python 3.13.14.** The available specialists identify ATLAS as the protocol 1.0 reference. Its implementation was available at `D:\ALTAS\atlas`. A separate SHARED_CONTRACT package was unavailable in the inspected reference locations.

[The differential tests](../tests/test_protocol.py) load the actual ATLAS, TITAN, FORGE, ORACLE, NEXUS, ATHENA, QUANTUM and MUSE schemas with bytecode writes disabled. They compare the status vocabulary, request field order, result defaults, manifest keys and a set of accepted and rejected request variations. Each peer's request and context objects were submitted to SENTINEL, and its result class reconstructed the serialized response. ATLAS's nested output validator accepted a real audit bundle. TITAN's next-step schema accepted the delegation recommendation. An ATLAS mock gateway supplied 13 input and eight output tokens, both reported correctly.

| Data | Wire location |
|---|---|
| Evidence-linked finding | `findings[].text` and `source_ids` |
| Evidence location | `sources[].id`, mapped to a local file reference |
| Structured assessment including remediation | `calculations[0].inputs.security_assessment` |
| Trusted policy decision | `calculations[0].inputs.policy_decision` |
| Regression outcomes | `verification[]` with passed, qualified or failed status as applicable |
| Authorized specialist handoff suggestion | `suggested_next_steps[]` |
| Model counts, resource consumption, errors | `usage` and `errors` |

No top-level wire extensions are required. Host capabilities are off-wire. The runtime accepts the peer context's approved byte snapshots and uses conservative defaults for optional SENTINEL-only facilities. Unknown wire fields keep the shared validation behavior. A credential-shaped task identifier fails safely before it can be echoed.

To repeat the peer suite, point `SENTINEL_REFERENCE_ROOT` at the parent of the specialist directories and run `python -B -m unittest -v tests.test_protocol` with the optional nested-validator dependency available. Absent peers are reported as skips. The recorded run had zero skips. Production discovery, binding to JARVIS's identity store and live dispatch remain unverified.
