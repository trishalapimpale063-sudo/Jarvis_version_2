# Research capabilities

| Mode | Initial branch cap | Search-call cap | Source/document cap | Ranked passage target |
| --- | ---: | ---: | ---: | ---: |
| Quick | 1 | 1 | 3 | 4 |
| Standard | 3 | 4 | 8 | 10 |
| Deep | 7 | 10 | 16 | 20 |
| Verify | 3 | 5 | 10 | 12 |
| Academic | 4 | 6 | 12 | 16 |
| Documents | 5 | 0 | 16 | 16 |

Host grants may lower these budgets. An unresolved investigation can add one follow-up beyond the initial branch cap while staying within the search-call cap. The passage target is for initial retrieval. Additional passages can appear as counterevidence, comparison cells or direct citations. The task never activates another agent.

## What each investigation returns

- **Verify** accepts individual declarative claims in `context.claims` or extracts targets from the objective. It checks accessible passages for support, incompatibility, context and freshness. Exact evidence IDs identify both sides of a dispute.
- **Academic** retrieves deposited metadata and abstracts, records author names, DOI and reference identifiers when supplied, and locates statements about design, sample size, controls, analysis, limitations and replication. Missing observations are representable as null. Methodology extraction is lexical. Statistical quality and peer-review status can require expert review.
- **Technology and current events** retain separate publication, announcement/event, effective/availability and retrieval dates. Release notes, previews, deprecations and independent evaluations receive distinct labels when the wording or supplied provenance supports them. Date detection works best with structured metadata or explicitly labeled dates.
- **Comparisons** accept `context.entities` and `context.criteria`. Cells identify the source passages addressing that subject and criterion. Missing cells remain visible. Constraints and procedures from different studies can require human reconciliation.
- **Synthesis** separates source statements, corroborated source statements, unsupported propositions, user assumptions, incomplete comparisons and unresolved disagreements. Independent corroboration requires distinct host-supplied origin identifiers. Multiple publications repeating the same text do not establish independent confirmation.
- **Graph and export** provide JSON relationships between questions, claims, source passages, findings, assumptions and verdicts. Markdown and text support reading. CSV contains one row per selected passage with its source, location and access level.

## Document support

| Format | Locator and interpretation |
| --- | --- |
| TXT / Markdown | Line number and nearest Markdown heading. UTF-8 and UTF-8 BOM are supported. |
| CSV | Header/value pairs and ending physical line. Quoted fields use the standard CSV parser. |
| JSON | Paths to scalar values. Duplicate keys, nonfinite constants and excessive nesting are rejected. |
| HTML | Visible body blocks and heading locations. Navigation, scripts, styles, forms and common page furniture are excluded. |
| DOCX | Paragraph and recognized heading. Table text is available through its constituent paragraphs. |
| XLSX | Worksheet XML identifier, row and cell reference. Reads literals, inline/shared strings and cached values. Spreadsheet formulas never run. |
| PDF | Optional pypdf extracts text page by page. An empty page is identified in the limitations. Encrypted and over-limit PDFs produce a structured limitation. |

The memory index is incremental during a research session. Updating the same source replaces previous passages. Exact content duplicates collapse across source IDs. Ranking uses token frequency and corpus rarity. Fuzzy duplicate detection, general semantic search, OCR and a graphical interface are outside this implementation.
