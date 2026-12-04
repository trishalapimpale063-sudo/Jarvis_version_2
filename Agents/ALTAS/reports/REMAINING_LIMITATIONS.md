# Remaining limitations

| Area | Verified behavior | Remaining work or boundary |
|---|---|---|
| Live model | Deterministic gateway, structured selection, bounded retries and cancellation tested. Loopback readiness probe was attempted. | No configured reachable Ollama instance. Generation quality, provider token accounting, live streaming and the same-model comparison require an installed model. |
| JARVIS | Importable async contract, process interface, discoverable manifest and synthetic host fixtures. | Actual JARVIS routing, identity, credentials, Android/Windows UI and end-to-end permissions were outside this independent workspace. |
| Research | Conceptual notes with provenance, same-series metadata and freshness checks, comparisons across dates. | The host must supply a licensed or public source adapter for current numbers. No live financial series was retrieved during agent evaluation. Curated references have a U.S. emphasis. |
| User questions | Supported calculation patterns, typed financial workflows and retrieval over reviewed notes. | Free-form requests beyond these patterns can require explicit fields. Retrieval matches concept aliases and can miss paraphrases. Educational responses use curated wording and abstain on unresolved scope. |
| Statements and projections | Single-currency reconciliation, ratios, whole-unit thresholds, same-period budgets and scenario cash plans. | The host must normalize scales, periods, accounting standards and currencies. Scenario volume and unit costs are constant within each case. Tax, inventory, financing and working-capital changes need separate modeling. |
| Attached files | Real CSV, XLSX and text-PDF parsers tested on synthetic documents. | PDF excerpts can lose reading order and tables. OCR, automatic statement mapping, FX conversion and workbook formula recalculation are outside this version. |
| Verification | Source links, explicit assumptions, positive denominators, unit-labelled results and deterministic numerical checks. | A balanced statement may still contain incorrect source figures. A dated URL or host assertion does not independently authenticate a filing. The verification layer has no statistical confidence model. |
| Memory | Opt-in approved records with scope, quotas, provenance, updates, deletion and export. | Host account isolation, encryption, backup retention and consent UI belong to JARVIS. |
| Evaluation | Reproducible gold cases and boundary tests. An optional paired arithmetic benchmark is included. | Hand-selected cases have limited coverage. The measured latency is local and excludes provider traffic. There is no demonstrated live-model quality advantage. |

## Live validation sequence

1. Configure an existing local model and run the Ollama diagnostic, then one educational query with JSON output. Check the reported token counts.
2. Run the paired benchmark with that same installed model. Record the model name, hardware, results and observed latency separately from offline evaluation.
3. In a host-owned integration environment, bind an approved source adapter, test a known release and an intentionally stale one, and cancel an in-flight lookup.
4. Exercise registry discovery and the return of a partial result through the real JARVIS orchestrator before enabling it in the main application.
