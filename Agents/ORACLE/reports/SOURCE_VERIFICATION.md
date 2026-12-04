# Source and claim verification

A source ID is derived from its normalized public URL or approved document identifier. A passage ID binds that source ID, location and exact text. Every reported evidence row must resolve back to its indexed passage. A candidate citation additionally has to match the proposition, access level and source eligibility. A valid URL alone cannot establish a claim.

| Verdict | Condition in the deterministic verifier |
| --- | --- |
| SUPPORTED | An eligible passage states the same proposition, an equivalent supported quantity, or eligible passages establish both clauses of a supported conjunction. |
| CONTRADICTED | A passage gives opposite polarity or a conflicting point measurement in the same recognized frame. |
| PARTIALLY SUPPORTED | Only part of a compound claim is matched. |
| MISLEADING WITHOUT CONTEXT | A causal claim is presented against a passage describing an association for the same named terms. |
| OUTDATED | Matched records for a time-sensitive claim fall outside the host's freshness window. Recognized launch/announcement claims use the relevant event date. |
| INSUFFICIENT EVIDENCE | Matching evidence is absent, timing is unknown, only a discovery record is available, or comparable evidence disagrees. |
| NOT VERIFIABLE | The supported language rules identify a subjective or predictive judgment. |

## Credibility and independence

Each source records the access actually obtained, publisher or author when available, historical dates, known correction relationships and explicit limitations. A recognized publisher can be matched to an exact HTTPS host supplied by JARVIS. Preprints and promotional release materials carry contextual qualifications. A retraction flag or future publication date excludes a source from positive verification. Missing identity, date and independence remain visible. These are qualitative observations.

The verdict describes what the eligible corpus establishes. A user document can establish what that document reports. Its existence alone cannot authenticate the author, study design or underlying observation. Deposited correction relationships require reading the linked notice. Ordinary publication recency alone never resolves a conflict.

## Conflict handling

The engine preserves exact passages, source IDs, publication dates and any known independent origins. Polarity comparison requires an unchanged subject and predicate frame. Numeric comparison preserves scope, units and qualifiers. A small set of explicit duration, length and mass conversions supports equivalent units. Different populations, reference years, approximations and incompatible definitions can leave the comparison open. A trusted explicit supersession relationship can exclude an older record from a current claim assessment.

## Citation audit interface

In request.context.citations, supply objects with **source_id**, **location**, **quote** and **claim**. Obtain candidate values from the detailed report's **evidence** map. Each candidate produces a passed or failed protocol verification check. The suite exercises invented IDs, incorrect locations, invented quotations and unrelated propositions.

Statements that require paraphrase interpretation, implicit quantifiers or several inference steps can produce abstentions. The separate challenge records these as misses when a human reference verdict was available. [Evaluation results](EVALUATION_RESULTS.md)
