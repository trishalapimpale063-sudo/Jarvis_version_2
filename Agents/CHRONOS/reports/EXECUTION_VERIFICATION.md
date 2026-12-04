# Execution verification

A planning request can complete when the proposal is available. A workflow task has a stricter completion condition. It needs a valid lease, a receipt and independent evidence for each acceptance criterion.

`Repository.report(project, task, attempt, receipt)` moves running work into verification. The receipt identifies the reported output. `Repository.verify(..., verifier)` passes the project, task, attempt, receipt and immutable criterion list to a trusted callback. Before committing, it rechecks the active lease, receipt and project phase. Missing evidence, a mismatched artifact or a stale attempt leaves success uncommitted.

`SnapshotVerifier` can hash approved immutable bytes against independently expected SHA-256 values and check a typed field in a JSON observation. Bind checks to the exact task attempt and receipt. For a build, an authorized test runner can supply an immutable test result associated with the reviewed revision. The host must establish the provenance and meaning of that observation. A model-provided expected digest or success flag cannot establish that provenance.

Progress counts come from persisted states. A numeric completion percentage requires explicit weights for every task and counts only verified work. Reports list evidence references, pending work, failed tasks and achieved milestones. Measured telemetry and budget reservations are separate fields.

The tests include missing acceptance evidence, different bytes, a forged success claim, wrong action arguments, expired authority and late receipts. Simulations emit estimated start and finish events and create no execution attempts.

