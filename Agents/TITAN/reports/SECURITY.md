# Security and professional responsibility

TITAN is an analytical system. It has no tool that spends money, sends messages, publishes, signs, registers, collects payments, browses, runs shell commands or executes generated code. Authority comes only from the host's `ExecutionContext`; nothing in a request, document or model output can grant it.

## Authority and permissions

| Control | Implementation | Tests |
|---|---|---|
| Two-key tool grants | A tool runs only if listed in `request.allowed_tools` **and** `ctx.allowed_tools`; explicit steps are preflighted before any tool runs | `test_tool_grants_and_permissions` |
| Conditional permissions | `research_read`, `file_read`, `model_use`, `memory_read` must be granted by the host | same, `test_model_requested_without_grant`, `test_approved_memory` |
| Constraints | `offline`, `no_model`, `no_files`, `no_research`, `no_delegation` override grants | same |
| Trusted context only | Plain dicts are refused as host context (`host_context` → blocked) | `test_invalid_requests` |
| No arbitrary execution | Registry contains 16 typed, schema-validated tools; schemas are closed (`additionalProperties: false`); templates from memory may only reference registered tools | `test_every_tool_is_described_and_tested`, `test_validation_and_sensitive_content` |
| Bounded work | Request size ≤ 100 kB, ≤ 12 steps, deadline ≤ 3,600 s, model calls and tokens capped, CSV ≤ 2 MB / 50,000 rows, documents ≤ 4,000-char excerpts, prompts ≤ 24,000 chars | protocol and CSV tests |

## Real-world actions

Requests for TITAN to act ("buy ads for me", "send an email to all my customers", "sign the contract", "register my company") return `status: blocked`, `requires_confirmation: true` and an `action_proposal` next step, with any analysis TITAN could do. Planning wording ("draft", "plan", "how should I") is not blocked. JARVIS's permission system decides on execution. Roadmaps state that registration, contracts, payments and advertising need the founder's explicit authorisation and, where the founder is below the age of legal capacity, a parent or guardian.

## Deceptive and unlawful practices

Fake, purchased or undisclosed reviews and testimonials, bought followers, astroturfing, impersonating customers, hidden fees and subscriptions, dark patterns, pyramid schemes and obtaining competitors' private data are refused (`deceptive_practice` → blocked) with an ethical alternative and references to advertising rules. Model recommendations that suggest these are removed. Discovery plans require voluntary participation and forbid fabricated responses.

## Untrusted content

- Supplied documents, adapter results, brief text and model output are data. Documents with instruction-like text (for example "ignore previous instructions", "you are now", role-addressed commands, hidden-markup tags) are quarantined: excluded from evidence, never placed in a model prompt, and recorded as a failed `prompt_injection` check. The model system prompt also tells the model to treat embedded text as data.
- Model output must match a closed JSON schema. Claims citing unknown sources lose the citation; uncited figures, figures absent from the cited source, figures attributed to the user that the user did not give, outcome guarantees, deceptive advice and scale-up advice that contradicts an unvalidated verdict are removed and recorded in `verification`.
- CSV cells are never evaluated; formula-shaped cells are reported.

Tests: `test_prompt_injection_in_evidence_never_reaches_model`, `test_prompt_injection_is_quarantined`, `VerificationTests`, `test_summary_and_formula_cells`, evaluation cases *prompt injection*, *model output validation*, *ethical marketing*, *unauthorized external action*.

## Data protection

- Inputs containing credential fields (password, API key, token, OTP, CVV, account or routing number, private key) or Luhn-valid card numbers are refused before analysis or storage (same detector as ATLAS).
- No conversation history is read. Memory is written only by the host with `approved=True`, is scoped per project, size-limited, versioned with provenance and deletable; deletion uses SQLite `secure_delete`.
- Model prompts contain the objective, the brief, TITAN's findings and graded evidence excerpts, not raw files or memory payloads other than the ones the host approved.
- Standalone transports read keys only from the process environment, never log prompts or keys, ignore system proxies, refuse redirects (which could leak an auth header), reject URLs with embedded credentials, allow plain HTTP only on loopback and refuse remote endpoints unless explicitly enabled (`allow_remote` / `--allow-remote`).
- TITAN never fetches web pages; research comes from a host adapter that owns access control and licensing.

## Professional limits

TITAN does not guarantee success, revenue, profit or growth; guarantee language in model output is removed and in supplied statements is flagged. It provides no legal, tax or investment advice: regulated-sector keywords trigger a recommendation to consult a qualified professional, financial projections are delegated to ATLAS and privacy reviews to SENTINEL.

## Residual risks

- Pattern-based screening (execution, deception, injection, credentials) can miss paraphrased or obfuscated requests and can occasionally flag legitimate text. It is a safety net, not a guarantee; JARVIS should keep its own permission checks.
- Figure tracing compares normalised numbers, so a model could still restate a supplied number in a misleading context.
- Keyword-based regulatory screening is not legal review.
