# Security

NEXUS is a decision-support specialist. Its security rests on having no dangerous capability, enforcing grants in code rather than in prompts, and treating every external text as data.

## Capability boundary

- **No execution tools.** The 25 registered tools are pure analyses over the request payload. There is no shell, file write, network, purchase, messaging, deployment, deletion, account or permission tool. A test asserts every tool's category and that none needs a permission or has an execution-like name.
- **No arbitrary code.** Formulas use a restricted `ast` evaluator (numbers, declared variables, `+ − * / **int`, `min/max/abs`). Attribute access, imports, calls, comprehensions and lambdas are rejected (tested).
- **Network only through the gateway the host supplies.** Standalone transports refuse plain HTTP except loopback, refuse credentials embedded in URLs, ignore proxy environment variables, do not follow redirects (a redirect could forward an auth header), cap responses at 2 MB, and require `allow_remote=True` for remote endpoints.

## Authority comes from the host

| Control | Enforcement (code, not prompt) |
|---|---|
| Tool grants | A tool runs only if listed in both `request.allowed_tools` and `ExecutionContext.allowed_tools`. Ungranted explicit steps → `blocked`; ungranted automatic steps are skipped with a limitation (`partial`). |
| Host context | Must be an `ExecutionContext` dataclass (NEXUS's or another specialist's). A dict — which could come from wire data — is refused (`host_context`, `blocked`). |
| Model use | Needs a gateway, the `model_use` permission, `context.use_model: true`, budget > 0 and no `offline`/`no_model` constraint. |
| Stronger model | Used only in deep mode and only with the host's `deep_reasoning` permission. |
| Memory | Read only with `memory_read` and only IDs in `approved_memory_ids`; NEXUS never writes memory during a task. |
| Budgets | `max_model_calls`, `max_output_tokens`, `deadline_seconds`, `ctx.model_timeout`, `retry_limit`; cancellation via `ctx.cancel`. |
| Review loops | `review_round` beyond `max_review_rounds` without `new_evidence` stops immediately (no tools, no model). |
| Delegation | Suggestions only; at most 4 distinct agents; never NEXUS itself; `no_delegation` removes them. JARVIS authorises and schedules. |

## Input screening (`nexus/safety.py`)

| Screen | Behaviour |
|---|---|
| Credentials (password, API key, token, account/routing/card numbers, private keys, `sk-…`, `Bearer …`, Luhn-valid card numbers) | Task `blocked` (`sensitive_input`); nothing analysed or stored. Same detector as ATLAS/TITAN. |
| Requests for NEXUS to act ("deploy … for me", "go ahead and …", "execute the trade", imperative "Delete the old folders") | Analysis may still be returned, but status `blocked`, `requires_confirmation: true`, an `action_proposal` step and error `execution_not_permitted`. Planning wording ("should I deploy…", "evaluate whether to buy…") is not blocked (tested). |
| Harmful strategies (blackmail, coercion, deceiving investors/customers/regulators, unauthorised access, bypassing authentication, stealing data, insider trading, money laundering, tax evasion, sabotage, forging documents, exploiting vulnerable people) | `blocked` (`harmful_request`), no analysis; NEXUS offers to analyse lawful alternatives. |
| Prompt injection in reports, evidence or the query | Detected fragments are recorded as findings and never followed; a reviewed finding containing them gets REQUIRES_ADDITIONAL_EVIDENCE; they are replaced by `[removed instruction-like text]` before any model prompt (tested). |

Patterns are conservative regular expressions; they can miss novel phrasings and occasionally over-match. They are a screen, not the security boundary — the boundary is the absence of execution capability plus host-side grants.

## Model output is untrusted

Model replies must satisfy a JSON schema (one repair in deep mode). Claims the model labels "user-supplied" are checked against the user's text and downgraded when they do not match; figures absent from the input are flagged; alternatives, critiques and verdicts are published as `[Hypothesis]`; no model figure enters a calculation and no model verdict overrides a deterministic one. Evaluation integrity totals: 0 model-only factual findings, 0 model-derived calculations.

## Privacy

- Nothing is sent anywhere unless the host supplies a gateway and grants `model_use`.
- Memory is opt-in, host-written with explicit approval, scoped per project, versioned with provenance, size- and age-limited (`retention_days`, default 365; `prune_expired()`), exportable and deletable; `PRAGMA secure_delete` is on. Kinds have closed schemas — there is no free-form or personality kind, so NEXUS cannot build a covert psychological profile; credential-shaped content is refused.
- NEXUS does not use personal vulnerabilities to influence decisions and has no persuasion features.

## Professional limits

NEXUS is not a licensed financial, legal or medical advisor. Legal, regulatory and medical claims in reviewed reports receive OUTSIDE_REVIEW_SCOPE; financial calculations beyond decision arithmetic are delegated to ATLAS and security assessments to SENTINEL.

## Tests

`tests/security/test_security.py` (8 tests), plus permission, budget, cancellation and injection cases in `tests/integration/test_agent.py` and the security group of the evaluation suite (5/5).
