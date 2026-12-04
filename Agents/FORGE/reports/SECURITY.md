# Execution and recovery boundaries

| Operation | Enforced boundary |
| --- | --- |
| Source inspection | Trusted project root, relative path validation, regular-file checks, byte limits, link and reparse-point exclusion |
| Request execution | Host permission, host tool grant, request tool grant, operating mode and task restrictions |
| Model access | Explicit host grant, bounded evidence, optional selected excerpt, call budget, filtered input and validated output |
| Modification | One reviewed content change, exact patch ID, read/write grants, fresh digest and private recovery checkpoint |
| Test execution | Finite reviewed numeric expression grammar, or a separately approved snapshot and isolated runner |
| Retention | Host-owned memory, scoped note IDs and explicit consent for storage or deletion |

The read policy excludes dot-directories, credential-like paths, signing material, personal-data directories, links, devices and hard-linked source files. Known credential patterns cause source files to be withheld. A secret of an unfamiliar format can escape a pattern detector. Give FORGE a project-specific root and grant model access only to information the user is permitted to send.

Source and README content remain evidence. The tool catalog has no shell, installer, deployment, arbitrary subprocess, database execution or file deletion tool. Git inspection parses ordinary loose Git objects directly. Bounded numeric verification accepts short expressions over numeric values and a small set of operators, then evaluates without builtins. It does not import the project.

## Applying and recovering a change

1. Review the unified diff, current HEAD comparison where available and exact approval ID.
2. Choose a private checkpoint directory outside the target workspace. The host must protect that directory from other writers. FORGE records original bytes and before/after SHA-256 values.
3. The commit checks the anchor and hash again. It probes same-volume hard-link support, moves the original into a staging directory, and publishes the replacement using an exclusive hard link. Publication cannot overwrite a newly created destination. FORGE checks the resulting digest.
4. A failed publication attempts to restore the displaced original. A collision preserves the competing file and reports where the original remains. Normal rollback requires the checkpoint ID and matching post-edit digest.
5. If a process or machine stops during publication, review the private checkpoint and any `.forge-stage-*` directory beside the affected file. Compare hashes before restoring the saved original. Preserve any intervening edits. Crash recovery across power loss or filesystem corruption has not been demonstrated.

Patches use filesystems supporting same-volume hard links. An external editor holding a writable descriptor, hostile parent-directory replacements and administrator-level changes require OS isolation. FORGE's application path checks are intended for an authorized project under a trusted host. For adversarial concurrent processes, use a disposable filesystem snapshot or host sandbox.

## Isolated execution

The Docker adapter pins the local image, disables pulls and networking, drops Linux capabilities and uses a read-only container root with a limited writable temporary filesystem. It supplies fixed command arguments, limited process count, memory, CPU, duration and captured output. A host-injected runner is trusted to enforce equivalent isolation. Pure Python unit tests can be hostile to their own test harness and can misreport success. Interpret exit results alongside reviewed assertions. [Docker run reference](https://docs.docker.com/engine/containers/run/)

Windows junction and hard-link boundaries passed actual filesystem tests. Creating an ordinary symbolic link required a Windows privilege unavailable here, so that live fixture was skipped. The suite also exercised prompt-injection text, privilege escalation by request fields, stale approvals, cancellation, checkpoint conflict and a failed publication.
