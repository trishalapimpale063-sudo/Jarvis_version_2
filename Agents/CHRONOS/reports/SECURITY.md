# Security and privacy

The wire endpoint can calculate, propose or read a specific authorized project. A mutable repository handle, provider credentials, verifier callbacks, allowed tools, task scope and approval records come from trusted host code. Neither arbitrary JSON fields nor model text can grant these capabilities. Unknown workflow fields and executable instructions are rejected by the declarative parser.

The reference queue runs under the local operator’s OS identity. Restrict access to the database and backups using that account’s filesystem permissions. SQLite is plaintext. This package is intended for a trusted single-user host. Use a separate authorized scope for each project. Only approved artifact references and operational metadata belong in persistent state. A basic credential-pattern filter catches recognizable secrets in validated text. The host must still vet free text and restrict database access.

For an effectful reference-queue operation, bind the exact native tool, authorized target and SHA-256 of canonical JSON arguments. Obtain scoped approval and a finite expiry. Call `dispatch_authorized` immediately before the provider operation with the current permissions, allowlist and arguments. It atomically consumes one grant for that attempt. Repeat callers must reconcile a possible earlier effect. The trusted runtime must enforce its own native classification, cancellation and confirmation at actual dispatch. The native step adapter rejects a mismatch with the host-supplied effect classification and sets automatic action retries to zero.

Provider credentials are read from process environment or injected configuration. Remote providers require HTTPS and explicit opt-in. The CLI writes results to its caller, with no default file logger or telemetry exporter. Apply the host’s log retention policy when forwarding events.

Scoped memory is opt-in, versioned, exportable through `recall`, correctable with an expected version and deletable via `forget`. Entries expire after the chosen retention period, up to 365 days. The package has no shell, desktop takeover, messaging sender, payment API, hidden worker or service installer.

