# Defensive security review

| Boundary | Change or checked behavior | Remaining exposure |
|---|---|---|
| Tool intent and arguments | Typed project discussions withhold desktop tools. The plan and dispatch paths validate declared types, constraints and dependency references. Live-session inline schemas are checked separately. | Legacy plugins with genuinely open schemas still accept free-form parameters. General natural-language intent outside the tested grammar remains fallible. |
| Approval | Code Helper binds short-lived approval to a file path and content hash. Developer Agent asks again before another run after a revision. Existing app confirmations and package-install prompts remain in place. | Approved native programs inherit their user's operating-system access. |
| Credentials and logs | The connector vault uses current-user DPAPI. Live voice dispatch logs tool names instead of printing entire argument objects or output prefixes. Redaction and private-data tests used synthetic values. | Legacy provider settings and some plugin settings may store secrets in local configuration. DPAPI offers no isolation from other code running as that user. No credential migration was attempted. |
| Specialist packages | Matching manifests, an approved digest and a finite tool list precede dispatch. Workers receive a filtered environment and run under isolated Python startup in a temporary directory. | Dependency wheels, the Python installation and Windows itself remain trusted. Digest checks and loading are separate filesystem operations. |
| Specialist permissions | Per-agent snapshots use bounded names, types, counts and sizes. An injected document cannot authorize sends. Private file reports are withheld from NEXUS. MUSE export is constrained to its own task-local sink. | Protocol validation checks structure and references. It does not establish the truth of a cited claim. |
| Workers | The host kills and awaits unfinished workers. On Windows a kill-on-close job contains descendants. The specialist model gateway enforces budgets and checks reconciled usage. | The process shares the desktop user's privileges. Separate processes, Python isolated mode and a job object do not restrict all filesystem or networking APIs. |
| Editing | The journal uses atomic replacement, a workspace file lock, content digests, bounded relative paths and preflight conflict checks. Injected interruption and subsequent rollback were tested. | Noncooperating external writers and abrupt power loss between filesystem operations remain outside the exact-state guarantee. Journal backups contain local file contents and need the same access controls as the project. |
| Remote access and storage | Existing tests exercise private pairing, stopped leases, local memory recovery and confirmation. Remote integrations were left opt-in. | Public network deployment, third-party account permissions and long-term retention were outside the live verification. |

## Reviewing a specialist update

1. Review the proposed diff for the package under Agents, both manifests and pyproject.toml. Inspect changes to executable code, data, dependencies and required capabilities.
2. Run the native tests and the host protocol and permission tests on approved synthetic fixtures. A newly named tool receives no automatic host permission.
3. From Jarvis_Upgraded run `python tools/review_specialist.py atlas`, substituting the intended agent. This prints the approved and candidate SHA-256 digests from the same algorithm used for activation. A mismatch returns exit code 1.
4. After human review, update the one corresponding value in core/prime/approved.py, review the diff and rerun the relevant suites. The comparison command has no write mode.

No external security target was contacted. The security evidence is local and defensive.

## Follow-up on Windows

In the expanded checkout, Python 3.13 treated single-slash paths as relative on Windows. The allowed-folder guard now recognizes the root component before applying its folder comparison. The dedicated policy and tool-invocation tests both passed on the follow-up run. This check does not prove coverage of every junction, normalization case or tool-specific way of resolving a relative path. The desktop name field also strips markup and control characters and limits the stored name to 40 characters. A name is a presentation preference and grants no tool privileges.
