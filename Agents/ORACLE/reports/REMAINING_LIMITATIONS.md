# Delivery status and remaining limitations

| Status | Scope |
| --- | --- |
| VERIFIED | Standalone wheel and CLI, shared specialist envelopes and manifests, eight local document formats with the PDF extra, exact source provenance, indexed retrieval, conflict and citation checks, scoped memory, deadline and cancellation behavior, reports and graph exports. Live observations cover Crossref metadata and one public RFC. |
| MOCK_TESTED | Release chronology, paper comparison, cross-provider outages, model query planning, authorized excerpt selection, streaming and retry accounting, Wikimedia response handling, and the paired benchmark harness. |
| PARTIAL | Broad question decomposition, semantic routing, freshness inference, academic synthesis and compound claim verification rely on bounded templates, lexical retrieval and conservative language rules. Release terminology, study methodology and independence frequently need human review. |
| FAILED | Four of ten wording and reasoning challenge cases produced abstentions where the reference verdict was decisive. All failures are identified by case in the evaluation report. |
| BLOCKED | Live JARVIS registration and dispatch, live OmniRoute and generic-model comparison. The model-list endpoint refused the connection. Wikimedia needs a real maintainer contact for a live test. |
| NOT_IMPLEMENTED | OCR, embedding-based semantic retrieval, durable cross-process checkpoint recovery and optional Word/PDF report export. The installed report formats are Markdown, text, JSON and CSV. |

## Operational boundaries

- Search covers Crossref, an optional English Wikipedia adapter, authorized URLs and injected host providers. Comprehensive open-web search depends on a host provider with that coverage. Internet access is opt-in. PDF extraction needs the optional pypdf package.
- Lexical relevance can retrieve text about a topic without resolving its central question. Graph and comparison evidence should be inspected alongside original passages. Branch coverage indicates candidate evidence. It does not certify a branch as answered.
- Source labels identify publisher claims and declared methodological features. Metadata alone cannot authenticate an author, detect every correction or authenticate independent replication. A retrieval timestamp records access, while a publication date and an event date describe different facts.
- Source and claim filters can miss sophisticated manipulation. Host authorization, explicit data grants, constrained model outputs and deterministic tool checks remain essential. Scanned PDFs, complex tables, publisher-specific HTML and multilingual prose can yield incomplete extraction.
- An injected host provider is a trusted adapter with responsibility for its own transport, authentication and terms. Scoped memory is locally stored and versioned. It needs a host retention decision and suitable filesystem protections.
- Checkpoints support interrupted tasks within one process, the original wall-clock deadline and the original authorization scope. A completed or expired task needs a new request. Reports retain already examined evidence when time runs out.

The evaluated deliverable is a working research specialist with documented coverage. The installed peer contracts establish local interoperability. A running JARVIS orchestrator and a configured model provider are still needed to measure deployment behavior. [Evaluation](EVALUATION_RESULTS.md) · [Integration instructions](JARVIS_INTEGRATION.md)
