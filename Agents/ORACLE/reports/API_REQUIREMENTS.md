# API configuration and operating costs

| Integration | Configuration | Data sent and cost boundary | Delivery evidence |
| --- | --- | --- | --- |
| Local documents and fixtures | `--workspace` or `--mock` | Local processing. No API calls. | VERIFIED |
| Crossref | `--provider crossref` | Public bibliographic query. Public pool requires no key or paid subscription. Abstract availability varies by record. | VERIFIED live for metadata discovery |
| Wikimedia | `--provider wikipedia` with `ORACLE_WIKIMEDIA_CONTACT` containing your public maintainer email or contact URL | English Action API search and introductory excerpts. The contact appears in the User-Agent header. Public endpoint, subject to Wikimedia access limits. | MOCK_TESTED |
| Public pages | `--url` or `--fetch-results` with a discovery provider | Read-only HTTP requests to eligible public destinations, plus robots policy checks. | VERIFIED live against RFC 8259 |
| JARVIS search | Inject a provider or a read-only async lookup | Host controls credentials, access, billing and service limits. | MOCK_TESTED |
| JARVIS model | Inject `complete(ModelRequest)` and supply `model_use`, explicit query export and request opt-in | Uses the host gateway and its budget. Model selection, reply validation and usage accounting follow the specialist interface. | MOCK_TESTED with peer gateways |
| Standalone model | Set `ORACLE_OPENAI_BASE_URL`, `ORACLE_OPENAI_MODEL`, optional `ORACLE_OPENAI_API_KEY`, then use `--model` | Uses Chat Completions with structured output. Remote endpoints require `--allow-remote-model`. Charges depend on the configured provider. | Connection handling implemented. Live model BLOCKED |

The CLI reads process environment variables. `.env.example` lists settings without secrets. It does not load a dotenv file. No premium metadata service, paid search adapter, model subscription or automatic credit purchase is needed.

## Provider rules

Crossref exposes pool-specific rate and concurrency headers. The adapter serializes its own requests, spaces them by at least 1.1 seconds, observes returned rate intervals and stops using a provider after a failure. Use one shared provider instance in a host process to share its limiter. A record with year-only precision retains the original year as metadata. A day remains unknown. Deposited reference DOIs are discovery leads. [Crossref access and authentication](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/) · [Crossref API usage guidance](https://www.crossref.org/documentation/retrieve-metadata/rest-api/tips-for-using-the-crossref-rest-api/)

Wikimedia discovery serializes requests, supplies application identification and uses `maxlag`. Introductory extracts are discovery-level records. Full-page retrieval requires the separate web grant. Reuse of source material remains subject to its license. [MediaWiki search API](https://www.mediawiki.org/wiki/API:Search) · [Wikimedia User-Agent policy](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy)

## Diagnostics

`--health` checks the local package, manifest and optional PDF backend. `--providers` probes only the selected services. Use `--providers --model` to request the configured model list without generating a completion. Search provider probes perform a small real query. Status values include AVAILABLE, AUTHENTICATION_REQUIRED, RATE_LIMITED, UNAVAILABLE and MOCK_ONLY. An unconfigured provider has no successful connectivity status.

The model gateway sends only the objective during planning. Integrated hosts may separately grant individual source URIs for short excerpt ranking. Each submission consumes a model call, including a retry. Unknown token counts remain distinguishable through `usage_reported_calls`. The package reports actual token counters when supplied and provides no estimated invoice.
