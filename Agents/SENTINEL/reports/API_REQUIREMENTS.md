# API and dependency requirements

| Capability | Dependency and authority | Data crossing the boundary |
|---|---|---|
| Local audit, CLI, policy, memory and evaluation | Python 3.13 standard library. File reads require approved scope. | None |
| Shared JARVIS model | Inject an object implementing async `complete(ModelRequest)`. Grant `model_consult` and `model_use`. | Rule identifiers, occurrence counts and a fixed instruction |
| Standalone model | Select `--model MODEL`. Set `SENTINEL_OPENAI_BASE_URL` and a process-level key if the provider needs one. A remote provider also requires `--allow-remote-model` and HTTPS. | Same fixed payload |
| Public OSV | The host supplies `OSVProvider` with approved public coordinates, grants `advisory_lookup` and requests `live_advisories`. | Exact ecosystem, public package name and exact version |
| Canonical nested schemas in tests | Optional `jsonschema>=4.23,<5` and read-only reference modules | None |
| Build | Setuptools 77 or later. The tested offline build used the installed backend. | None for the supplied wheel |

`.env.example` lists environment variable names. The process reads its environment directly. The CLI does not automatically load configuration files into the environment. Integrated operation uses the caller's gateway and credentials.

`ModelRequest` matches the peer shape with messages, schema, max tokens, selected model and a function descriptor. `ModelReply` carries content, optional usage and function calls. The single accepted function encodes a priority selection. Unknown function names or arbitrary model text yield a partial result. The host selects brief, standard or thorough depth, with output ceilings of 48, 96 and 192 tokens respectively. The request budget can lower each ceiling. Provider-reported usage is recorded separately from unreported reservations.

The default model socket timeout in CLI audit mode is five seconds. The host's model timeout and task deadline also apply. Rate-limit retries have a short capped delay, a hard maximum of two retries and the request's call budget. Cancellation prevents subsequent analysis and publication of new model decisions. A request already submitted to a remote provider may consume tokens. The standard-library HTTP worker can finish socket cleanup after cancellation. Provider-side cancellation and billing depend on the provider.

`python -m sentinel --diagnostics` reports locally available paths. Adding `--model MODEL` requests provider discovery. A non-loopback base requires explicit remote opt-in. Network failures produce a structured status. The standalone adapter was exercised through a loopback HTTP fixture using the real transport. Real model accounts, billing and OmniRoute routing require deployment verification. `python -m sentinel --references` prints source provenance and applicability.
