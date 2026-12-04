# Persistence and recovery

The local repository uses a SQLite application ID and schema version 3. Opening an older CHRONOS database applies migrations in one transaction. Version 2 added resource profiles. Version 3 adds one dispatch reservation per attempt and a scoped reminder inbox. An effectful attempt still running at upgrade enters RECOVERY_REQUIRED because earlier releases did not record dispatch grants. Verified work and attempt history survive the upgrade.

Every claim uses BEGIN IMMEDIATE and commits task state, attempt ID, worker, lease, resource reservations and an event together. A second transaction consumes the one-use dispatch grant immediately before the host calls its provider. A crash between grant and provider response requires reconciliation. The host must fence all old workers when upgrading. SQLite closes the connection after each public operation.

## Restart procedure

1. Open the same database and run `--mode recover --workflow-id ID --db PATH`. Recovery fences expired attempts and returns the persisted state.
2. Inspect the latest checkpoint, attempt, receipt, current approval and outstanding dependencies. An unexpired lease remains reserved.
3. Ask the trusted provider or worker for its record using the stable idempotency key. A lost response can follow a successful action.
4. Record `observed` with a scoped receipt to enter verification. Use `confirmed_absent` only after checking for the effect and fencing the old worker. `abandon` terminates the attempt.
5. Obtain fresh effect approval before an eligible retry. Transient failures use bounded exponential backoff. Permanent denials remain terminal.

Verification commits a checkpoint in the same transaction as success. Snapshots contain task states, pending prerequisites, approval references, attempts, evidence and remaining project budgets. The latest 20 snapshots per project are kept. Attempts and idempotency records survive snapshot compaction. Scoped memory has its own expiry policy.

`Repository.backup(new_path)` uses the SQLite backup API and checks integrity. To inspect a backup, open it as a separate repository. Before using a historical copy for dispatch, reconcile every external operation that could have occurred after the backup, and fence the original workers. An older backup cannot know about later provider effects. Ordinary restart should use the current committed database.

The regression suite kills a separate fixture process after a committed claim and during an uncommitted update. Reopening preserves the claim, rolls back the partial update and requires reconciliation after expiry. Additional tests exercise competing claims, wrong attempt IDs, held resource locks and duplicate creation.

