# Protocol verification

**VERIFIED against the five installed specialist implementations.** Their reports identify ATLAS as the reference implementation of protocol 1.0. No separate finalized SHARED_CONTRACT package was located in the inspected project trees. ATHENA uses the ATLAS request and result envelope with its own agent identifier.

Differential tests run independently for ATLAS, TITAN, FORGE, ORACLE and NEXUS. They compare request and result field names and types, status values, result defaults, validation outcomes on boundary inputs, manifest keys, and the registered tool inventory. Each peer's request and host context ran through ATHENA. Each serialized result reconstructed through the peer's own AgentResult. The ATLAS output validator accepted the nested lesson bundle. ATLAS's mock gateway returned a reply that ATHENA consumed with the original 13 input and 8 output fixture tokens.

Educational payloads use the existing open `calculations[].inputs` object. Human-readable explanations use findings, conditions use assumptions, and machine checks use verification. Delegation suggestions carry type, agent_id and objective. Rich educational payload conventions and interactive controls need confirmation by a live Visual Hub consumer.

To repeat, run `python -B -m unittest discover -s tests -p test_protocol.py -v` with the five specialist roots beside ATHENA. Override paths with `ATHENA_ATLAS_REFERENCE`, `ATHENA_TITAN_REFERENCE`, `ATHENA_FORGE_REFERENCE`, `ATHENA_ORACLE_REFERENCE` and `ATHENA_NEXUS_REFERENCE`. Missing peer references produce skipped tests. Production host registration and dispatch remain unverified.
