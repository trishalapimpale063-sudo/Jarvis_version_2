# Security and privacy

## Authority boundary

JARVIS or the local CLI constructs the trusted ExecutionContext. The request supplies a subset of permitted tool names. External calls additionally require the relevant host permission. Wire context cannot grant filesystem paths, outbound access, model credentials, memory access or a new tool. Sources and model suggestions are data. There is no operating-system command tool.

The optional host authorize_objective callback can decline a task before search, file parsing or model calls. Failure of this host check blocks execution. Built-in rules cover selected requests involving private dossiers, unauthorized access and harmful operational actions. Hosts that accept arbitrary public traffic need their own policy and tenant authentication. English pattern checks have limited coverage.

## Network boundary

- Research URLs use public HTTP(S) on ports 80 or 443. Embedded credentials, common secret-bearing parameters, restricted hostnames and nonpublic addresses are rejected.
- All addresses in a DNS answer must satisfy the public-destination policy. The connection uses a validated numeric address. TLS validates the original hostname. Redirects pass through destination, domain and publisher policy checks again.
- Page retrieval reads robots rules and declines restricted pages. Unsupported crawl-delay and request-rate policies cause abstention. The client limits redirects, response bytes, header size, transfer encodings, chunk counts and wall time.
- Research connections carry no cookies, API credentials or inherited proxy. Explicit model transport is separate. Only a host-configured model endpoint may use loopback HTTP. Remote model endpoints require HTTPS and remote-use opt-in.
- Web grants distinguish supplied URLs from discovery-result downloads. Queries containing recognized credential patterns are withheld. Hosts must consider the objective itself when granting query export.

## Local files and models

Host integrations supply byte snapshots. The CLI reads eligible regular files from one explicitly selected directory, rejects recognized symlinks/reparse points and skips hidden names. Snapshot size, entry counts, archive expansion and page limits are enforced. Use a stable approved directory while snapshotting. Office processing accepts text and cached cell values. XML declarations that introduce a document type are rejected. PDF and Office workers are killable subprocesses. They are not an OS security sandbox with a hard process-memory quota.

External documents cannot add tools, grant permissions or trigger commands. The model planning path receives the objective. Passage ranking receives only short excerpts from source URIs individually approved in the trusted host context. Returned evidence IDs are checked against the actual candidate set. Suspicious instructions and recognized credential strings are withheld from passage selection. This narrow filter cannot recognize every private fact. Reports and approved memory exports can contain sensitive material from deliberately supplied documents.

## Retention and operational limits

The default workflow stores its index and evidence in memory. A checkpoint store belongs to a single authorization scope and expires against the original deadline. SQLite retention requires an explicit host call to save a record. Version, saved time, retention expiry and provenance can be reviewed. Expired items are purged on access. Retained SQLite data uses filesystem access controls and is unencrypted. Deletion is logical and does not promise forensic erasure.

Network and model services may have already received a request when a cancellation arrives. Cancellation prevents subsequent workflow work and bounds local waiting. A submitted external service request may finish at the provider. Production deployments should use separate OS accounts, current parser dependencies and provider-level spending limits appropriate to their environment.

Security tests use controlled fixtures for mixed DNS, local addresses, redirects, robots restrictions, invalid framing, injected document text, secret filtering and denied host grants. The live RFC check exercised public TLS, publisher policy and bounded extraction.
