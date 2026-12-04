# Security and privacy

## Authority and data flow

The host creates ExecutionContext. Task data cannot create file grants, publisher approvals, gateways, memory handles or tool permissions. The executor preflights the full requested plan against the intersection of task and host grants. Explicit steps also have closed input schemas. Each request has a deadline. Known caller restrictions narrow the available operations.

ATLAS has no trading, payments, purchasing, bank login, arbitrary shell, dynamic code evaluation or general website retrieval API. Its one child-process entry point is a fixed Python document parser selected by package code. The report generator returns text in the task result. Saving, sending and other external side effects belong to JARVIS.

## Documents and sources

The host grants exact document byte snapshots. The standalone CLI reads a path only when its caller passes a file flag or a request envelope path. Documents have a 4 MiB input limit and a child-process time limit of 12 seconds, bounded further by the task deadline. XLSX requires defusedxml and read-only mode with external links disabled. Expanded ZIP entries and workbook dimensions are bounded. Formula cells are never evaluated and cause a requested numeric sum to fail. CSV totals require a consistent declared currency on every row.

PDF parsing accepts unencrypted text PDFs up to 50 pages and returns labelled excerpts. Extracted text, spreadsheet headers, source titles and report strings are untrusted text. The host should escape these strings for its display technology. The child process runs with the local user's OS rights. Its size and time limits are resource controls. For high-risk public uploads, use a host-managed low-privilege sandbox with OS-level memory limits.

Research checks the exact approved publisher hostname, HTTPS scheme, series ID, publication and observation dates, same-date units and agreement. It withholds values on a conflict, unapproved origin or stale observation. The host adapter is responsible for authenticating retrieval. A user-supplied citation can pass metadata checks without ATLAS ever contacting its URL.

## Models and private information

Only an explicitly authorized educational model request can send query, objective and a small set of public notes to a gateway. Task files, full research results, project memory and unrelated JARVIS state stay outside the model prompt. A model can select existing evidence IDs. Its proposed functions cannot open files, expand a grant, launch agents or submit transactions. Invalid responses yield a structured limitation and the deterministic evidence where available.

There is no automatic task logging or conversation retention. The terminal intentionally prints the requested results to stdout. Protect host logs, exports and shell history according to the sensitivity of inputs. Common credential fields, key patterns and payment-card-shaped strings are rejected at task input and memory writes. Approved document excerpts and headers are screened for common credential fields. Pattern checks have false positives and misses. Only supply the data needed for the objective.

## Stored records

SQLite memory is opt-in and separate from ephemeral task state. Only host API calls with explicit approval can add or replace records. Queries, updates, exports and deletions include the project scope. Quotas are checked inside a serialized write transaction. SQLite secure deletion is enabled for the connection. OS backups and previously exported copies have their own retention policies.

Protect the database and approved files using the host's filesystem permissions and disk encryption where required. The package supplies no database key management. A project scope isolates records for compliant host code. Any program with direct database access has the privileges of its OS account.

## Verification

The automated suite exercises denied tool and file access, untrusted context fields, local-only constraints, credential-shaped text, cancellation, conflicting observations, invalid model output, scoped memory isolation and concurrent quota enforcement. These are functional boundary checks. Host IAM, the real JARVIS permission service and external provider retention require integration testing in the deployment environment.
