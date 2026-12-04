# JARVIS integration

1. Discover `agent.json` and resolve `chronos:execute_task` in a Python 3.13 environment. This build leaves the desktop and Android installations untouched.
2. Resolve project scope and actor identity in JARVIS. Construct an off-wire `ExecutionContext` or a compatible peer context. Grant a task-specific tool intersection and add `model_use` or `project_read` only when required.
3. Invoke the asynchronous entry point. Handle the shared status and structured errors. Extract the proposed workflow from `calculations[0].inputs.workflow` and present it for scope review.
4. Resolve native tools and parameters from the trusted host registry. `integrations.native_steps(workflow, bindings, TaskStep)` constructs native-shaped records for unconditional graphs. Each binding supplies tool, target, arguments and trusted effect classification. The adapter preserves explicit root dependency lists and disables native retries. Conditional and optional edges require host policy mapping.
5. Apply the existing desktop task engine’s permissions, confirmation, resource admission, worker cancellation and self-healing features. Choose one queue owner per workflow. The CHRONOS SQLite queue is available for standalone use.
6. Return authenticated task receipts and independent verifier observations. Publish verified state changes using the existing Command Center event bus. The desktop runtime was inspected read-only and production registration is pending.

When using the reference queue, stop or fence workers on the previous package version before upgrading. Invoke `dispatch_authorized` once for a claimed effectful attempt immediately before the external call. Pass the returned idempotency key to providers that support it. A `dispatch_reserved` event records the grant. Completion still requires a provider receipt and independent verification.

## Command Center payloads

`events(project, after, limit)` returns ascending sequence numbers with project, task, UTC epoch seconds, kind and details. Store the last consumed sequence as the cursor and de-duplicate by database identity and sequence. State-change details include previous and current state. Project control, peer result, approval, revision and reconciliation events carry corresponding references.

Use the status report for the initial dashboard snapshot. Separate assignments from participating specialists, approved reminders from delivery receipts, model reservations from provider usage, and estimated schedule bars from observed attempt intervals. Display a numeric percentage only when `verified_percent` is present. The briefing and event interfaces require the same project scope as status reads.

