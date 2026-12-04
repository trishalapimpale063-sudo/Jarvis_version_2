# Cross-agent review

NEXUS reviews protocol-1.0 results from other specialists and analyses disagreements between them. It does not claim its judgement outranks a specialist's domain expertise: it checks evidence, consistency and scope, and routes domain questions back to the owner.

## Input

`context.reports` — a list where each item is either a bare protocol-1.0 `AgentResult` dict or a wrapper `{agent_id, objective, model, result}`. The wrapper lets JARVIS pass each specialist's delegated objective (used to detect objective differences) and underlying model (used to flag correlated agreement). Optional: `context.evidence` (items that `supports`/`contradicts` findings, referenced as `agent#n`), `context.positions` (structured `{agent_id, topic, stance, claim, evidence}`), `context.opinions` (`{source, model, text, evidence}`), `context.models`.

Every report is validated against the protocol-1.0 result shape; malformed reports are listed as not reviewed (outcome OUTSIDE_REVIEW_SCOPE) instead of crashing the task. Report text is scanned for instruction-like content, which is recorded and never followed.

## Per-finding outcomes

| Outcome | Assigned when | Protocol status |
|---|---|---|
| SUPPORTED | cites resolvable documented sources (documents, measurements, file snapshots, dated URLs) and is not contradicted | passed |
| SUPPORTED_WITH_LIMITATIONS | sources are derived (task input, calculations), labelled partial, partly missing, or the wording claims more certainty than the evidence | qualified |
| REQUIRES_ADDITIONAL_EVIDENCE | no resolvable non-hypothetical source, labelled Unverified/Assumption/Hypothesis, contains instruction-like text, or lies in another specialist's domain | qualified |
| OUTSIDE_REVIEW_SCOPE | legal, regulatory or medical correctness (provenance checked only), or malformed report | qualified |
| INTERNALLY_INCONSISTENT | contradicts another finding of the same report (negation pair or >25% quantity difference) | failed |
| CONFLICTS_WITH_OTHER_FINDINGS | disagrees with another specialist's finding | failed |
| CONTRADICTED_BY_AVAILABLE_EVIDENCE | supplied evidence contradicts it, its own failed check matches it, or the specialist labels it contradicted | failed |

Checks appear as `verification` entries `subject:review:<agent>#<n>` with the outcome name at the start of `detail`, plus one `subject:review:<agent>:overall` per report. Non-supported findings are quoted verbatim in «…» (truncated with an ellipsis), never rewritten, with the original source IDs namespaced as `<agent>/<source-id>` and listed as `specialist_report` sources ("not re-fetched or verified").

Report-level checks: `completed` status despite failed own checks; one calculation name with two values; certainty language in the summary while limitations or qualified checks exist; unsupported findings with no stated limitations.

## Disagreement analysis (no majority voting)

1. **Detect** pairs of findings from different agents that share topic words and (a) give different quantities in the same unit family (>25% apart), (b) take opposite stances (proceed vs hold/constrain), or (c) make opposite claims about the same subject.
2. **Compare evidence** per side: documented / derived / unsupported.
3. **Objectives**: wrapper objectives with little overlap are reported as a source of conflict.
4. **Assumptions**: contradictory assumptions across the two reports are quoted.
5. **Resolvability**: quantity conflicts → measurement or reference-class estimate by the domain owner; unequal evidence → the evidence currently favours the better-supported side, the other needs evidence; both documented with different objectives → a value trade-off for the user; neither supported → gather evidence before deciding.
6. **Decision under conflict**: when a proceed-vs-hold conflict involves supported evidence, NEXUS recommends a staged, reversible step that satisfies every raised constraint over an irreversible commitment.
7. **Targeted follow-up**: one delegation suggestion per conflict to the specialist who owns the disputed fact (capped at four agents per task).
8. **Preserve dissent**: every conflict is a `[Unresolved conflict]` finding and a failed `subject:conflict:…` check; the limitation states how many remain unresolved.

Structured `positions` with opposite stances on the same topic are reported with their evidence counts; an uneven split is explicitly "not evidence".

**Agreement is not verification.** Statements from several sources that say the same thing are grouped; if none cites independent evidence the group is reported as unsupported, and if they share one underlying model the correlated-error risk is stated. A failed `subject:agreement_independence` check records it.

## Verified behaviour (tests and evaluation)

On `examples/specialist_reports.json` (ATLAS budget, TITAN launch plan, FORGE estimate, ORACLE competitor research) NEXUS finds: TITAN "launch the MVP within 4 weeks" vs FORGE "requires at least 12 weeks" (quantity); TITAN launch vs FORGE "delay the launch" and ATLAS "exceeds available funds" (recommendation); TITAN "no direct competitors" vs ORACLE "three direct competitors" (factual — the evidence favours ORACLE: documented vs an assumption); the agents' different objectives; TITAN's "students will pay" as REQUIRES_ADDITIONAL_EVIDENCE. Two unrelated reports produce no conflict (precision case).

## Known limits

Conflict detection is lexical. It misses paraphrases with no shared words (for example "product" vs "MVP" only, or "Europe expansion" vs "EU launch") and can pair findings that share a word but address different things. JARVIS can pass structured `positions` for precise comparisons. See [remaining limitations](REMAINING_LIMITATIONS.md).
