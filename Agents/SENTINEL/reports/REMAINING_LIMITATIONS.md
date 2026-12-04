# Remaining limitations

| Area | Current boundary | Evidence needed to extend the claim |
|---|---|---|
| Application code | Selected Python AST rules, text indicators, JSON metadata and configuration subsets. Framework aliases, middleware, generated code, deployment overrides and indirect flows can be missed. | Reviewed call paths, deployed configuration and application-specific tests |
| Authentication | Explicit cookie flags, token options, hash indicators, reset/OAuth/admin metadata | Identity-provider behavior, actual session expiry, registration, recovery and email verification tests |
| Authorization and host identity | The reference gate accepts trusted state. A Python caller with process privileges can manufacture that state. | Independently authenticated host context, immutable dispatch arguments and fresh authorization |
| Platform review | Android manifest and declared controls, Windows metadata, Firestore patterns and IAM statements | SDK-specific policy, effective cloud grants, runtime consent, reviewed device enrollment and deployment state |
| Version matching | One curated offline record. Exact numeric final releases and selected simple comparisons. Partial lockfile support. | Complete resolved inventories, fresh advisories, environment marker evaluation and runtime exposure |
| Evidence handling | Static secret detection has false negatives. A plausible token is never tested using an account. Package names and version declarations can identify proprietary projects. | Source owner review, verified rotation where indicated and authorized sharing rules |
| Local scope | Windows fixed local disks and trusted snapshots supported. Handle checks and link rejection guard ordinary local reads. Concurrent hostile mutation is outside the verified filesystem model. | Host-created immutable snapshot for adversarially mutable or network-backed projects |
| Budgets | Bounded inputs, work units and outputs. Parsing and kernel I/O yield between bounded units. | OS process isolation for hard CPU, RAM and preemption guarantees |
| Integrity | SHA-256 differences establish content changes. They cannot attribute intent or establish that an unobserved file was deleted. | Authenticated release manifest, expected-change record and trustworthy collection |
| Memory | Scoped local SQLite records, revision checks and expiry on access. An exported backup has its own retention lifecycle. | Host access control, backup deletion and approved encryption at rest |
| Model reasoning | Structured priority selection tested with a peer gateway and loopback HTTP fixture. Local generic-model discovery timed out. | An available authorized provider and a same-evidence comparison before any model-quality claim |
| Production security | Full Android-to-desktop enforcement, public service uptime, continuous monitoring, enterprise identity and compliance certification are outside this standalone release. | Authorized integration and deployment-specific verification |

A partial report retains earlier evidence, reports limits and leaves unknown areas open. An assessment can complete with confirmed findings or with failed regression checks. The owner should inspect findings and verification outcomes alongside the task status.
