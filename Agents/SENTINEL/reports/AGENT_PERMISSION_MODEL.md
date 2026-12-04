# Agent permission model

The trusted host creates an `Authority` containing an authenticated specialist, task ID, known tools, granted permissions, scoped grants and any bound confirmations. An `Action` identifies the agent, task, tool, operation, resource and SHA-256 digest of normalized arguments. A grant is an exact match. The evaluator is synchronous and has no I/O or model dependency.

| Outcome | Meaning at dispatch |
|---|---|
| ALLOW | All supplied requirements passed for this exact action and state. Apply the runtime's own gates before execution. |
| DENY | Identity, scope, tool, permission or device state failed. Stop. |
| REQUIRE_CONFIRMATION | A trusted, action-bound approval is missing. Return to the owning UI. |
| INSUFFICIENT_INFORMATION | Input or host authority is incomplete. Stop. |

`desktop_decision` recomputes the argument digest, consults the native classifier and retains local confirmation for consequential actions. The integration test uses the actual Windows classifier. A change to the message body invalidates the earlier approval. A production dispatcher must recheck current state, expiry and revocation and atomically consume one-use approvals at the point of dispatch.

## Specialist review

A trusted map in `ExecutionContext.specialist_tools` defines each specialist's allowed tool set. In the CLI, `--tool-policy` explicitly loads that map. A manifest file supplies requested capabilities only. It cannot authorize itself. The included ATLAS fixture requests a calculator and an email tool against a calculator-only test baseline. The excess tool is identified by its array position. Without a baseline, the report records uncertainty and can flag consequential requests for review.

Scope each specialist to its actual task. ATLAS can receive a financial document snapshot, TITAN an approved business brief, FORGE a bounded code snapshot, ORACLE approved research sources and NEXUS a decision record. ATHENA can receive educational material, QUANTUM an approved dataset, MUSE an approved design asset, SENTINEL local evidence and CHRONOS a planning record. These examples confer no live privileges. File and network access, data source, external effects, confirmations, execution limits and model budgets belong in trusted dispatcher state.

The offline `policy` mode accepts a proposed action and a separately supplied authority. The normal result reports the decision and whether confirmation is required. `agent.json` declares no universally required permissions. Every operational tool still checks its conditional permission. The local audit capability is a composite read permission, so a host requiring a narrower operation should grant an individual mode.
