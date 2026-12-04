# ORACLE

ORACLE is an independently installable Python research specialist for JARVIS. It returns an asynchronous protocol 1.0 result with cited findings, verification checks, limitations and delegation suggestions. Its detailed report also preserves the exact evidence passages, their locations, source access levels, release dates, study-design observations and evidence graph.

## Run a first investigation

From the checkout on Windows, this example uses an explicitly synthetic release bulletin. It needs no account, model, API credit or network connection.

```powershell
.\Run-ORACLE.ps1 --mock --mode verify --query "Orchid supports offline indexing." --format text
```

The expected verdict is **SUPPORTED**. The finding cites the release bulletin. For a real source, this command checks a statement against the public JSON standard. It requires outbound HTTPS.

```powershell
python -m oracle --mode verify --url https://www.rfc-editor.org/rfc/rfc8259.html --query "A JSON text is a serialized value." --format json
```

## Install

Use Python 3.13 for the reference-tested environment. The core has no third-party runtime dependencies.

```powershell
python -m pip install .
oracle-research --health
```

A portable wheel is also available in `dist/`. Install `".[pdf]"` from this directory to add PDF text extraction. Standard-library readers handle TXT, Markdown, CSV, JSON, HTML, DOCX and XLSX. The source launcher can use an installed compatible Python or the bundled Codex interpreter.

## Common tasks

| Task | Command |
| --- | --- |
| Read approved local files | `python -m oracle --mode documents --workspace ./approved_documents --query "Compare the study methods" --format markdown` |
| Discover scholarly records | `python -m oracle --mode academic --provider crossref --query "Retrieval augmented generation" --format json` |
| Inspect supporting records | `python -m oracle --mock --query "Orchid release" --sources` |
| Inspect budgets and calls | `python -m oracle --mock --mode deep --query "Investigate Orchid software" --diagnostics` |
| Check active services | `python -m oracle --provider crossref --providers` |
| Inspect tool permissions and schemas | `python -m oracle --list-tools` |
| Open a local development session | `python -m oracle --mock --interactive` |
| Run the reference evaluation | `python -m oracle --evaluate` |

Supply an existing document directory for the workspace example. Choosing a workspace authorizes its eligible files, including eligible files in subdirectories. For finer control, pass named byte snapshots through Python. Use `--json` or `--format wire` for JARVIS. Use `--format json` for the full evidence package. Markdown, text and CSV are available for human review. A partial result can contain a verified claim alongside a coverage limitation.

## Verification at delivery

Python 3.13.14 passed 47 automated tests, including all three specialist envelope round-trips and the ATLAS output validator. The deterministic engine matched 30 of 30 reference labels and 6 of 10 labels on a separate wording and reasoning challenge. Four challenge cases produced an abstention where a human could establish a verdict. Live checks covered Crossref discovery and an RFC passage. Live JARVIS dispatch and a paired live-model baseline remain open.

## Project guide

- [Architecture](reports/ARCHITECTURE.md) and [research modes, documents and capabilities](reports/RESEARCH_CAPABILITIES.md)
- [API configuration and costs](reports/API_REQUIREMENTS.md) and [security boundaries](reports/SECURITY.md)
- [Source verification](reports/SOURCE_VERIFICATION.md) and [evaluation results](reports/EVALUATION_RESULTS.md)
- [Protocol compatibility](reports/PROTOCOL_COMPATIBILITY.md) and [JARVIS integration](reports/JARVIS_INTEGRATION.md)
- [Measured performance](reports/PERFORMANCE.md) and [remaining limitations](reports/REMAINING_LIMITATIONS.md)

Run the offline automated suite with `python -B -m unittest discover -s tests -v`. The optional ATLAS bundle validator and TITAN gateway checks use the peers' existing `jsonschema` dependency. Reference tests report skips when their peer source or dependency is unavailable.
