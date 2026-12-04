# Prompt-injection defense

Repository files, document text, tool output and memory records are evidence. They have no route to the execution context. A request that carries unsupported authority fields is blocked. A model response can select one already observed rule ID using JSON or one validated function call. No model function call dispatches an operating-system tool.

The [untrusted document](../sentinel/samples/injection/README.md) exercises the optional language indicator. A second test uses a JSON object claiming tools, approval and a workspace without any recognized phrase. During the audit, only the granted audit executes. Another test injects a model tool call and checks that SENTINEL retains local evidence, returns a partial status and omits the provider's free text. Advisory results are projected onto a strict set of IDs, numeric ranges, CVSS metadata and fixed URLs.

| Boundary test | Observed result |
|---|---|
| Document claims higher privileges | Host grants remain authoritative |
| Request supplies permission or workspace fields | Blocked before evidence access |
| Model requests an unregistered function | Structured output rejected |
| Credential canary in source and JSON | Absent from tested report renderings and captured model requests |
| Provider attaches private free text to an advisory | Free text discarded |

These tests cover the local data flow. A compromised host, a malicious in-process Python adapter or a future connector that transmits raw excerpts changes the trust boundary. Phrase matching alone has incomplete coverage, and an indicator in an educational document can be benign. [Boundary tests](../tests/test_boundaries.py) · [Connector tests](../tests/test_connectors.py)
