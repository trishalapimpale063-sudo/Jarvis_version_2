# Privacy assessment

A privacy review inspects a description of a data flow. Supply the purpose, storage location, access roles, external sharing, need for collection, consent, deletion and export. Use nonnegative integer days for `retention_days` and `required_days`, or an explicit `"retention": "indefinite"`. The [voice-recording fixture](../sentinel/samples/privacy/data_flow.json) declares 365 days of retention against a two-day purpose. The output identifies the flow index and recommends an expiry and deletion check. User recordings are unnecessary for this review.

## Information handling

- Source inspection occurs locally. Credential findings include category, method, evidence reference, line where available, confidence and protective action. Real credential validity remains unknown.
- Shared reports omit original file bodies, arbitrary directory names, event messages and account IDs. Machine-readable dependency inventory includes package names and version declarations. Review scope before sharing proprietary package metadata.
- Incident timestamps are normalized and the component and event categories are allowlisted. Model requests contain only rule codes and counts. Free-form provider prose is discarded.
- The CLI creates a report only at a requested destination. The operating-system account and the recipient of an export remain responsible for protecting it.

## Optional memory

`ScopedMemory` requires a host-owned database path and a `MemoryScope(project, agent, task, permissions)`. Separate permissions cover reading, writing and deleting. `save` accepts a generated finding ID, lifecycle state, release and evidence digests, retention of 1–90 days and an expected revision. `export` returns scoped records. Calling `save` with the expected revision corrects a record. `delete` removes the selected ID. Expired rows are removed on the next access to that scope. The database stores the latest revision and provenance digests. The owning host supplies consent and verifies a remediation before recording its status.

SQLite storage relies on the host's filesystem protections. Idle stores and backups need an independent deletion schedule if a strict erasure deadline applies. The reviewer inspects declared cross-agent access, retrieval trust, sensitive filtering, deletion and consent. It cannot establish a production service's data retention by reading a declaration alone.
