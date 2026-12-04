# Threat model

| Asset and boundary | Failure mode | Implemented control | Remaining verification |
|---|---|---|---|
| Dispatcher authority and task JSON | Forged identity, grant or confirmation | Host-only context, exact action matching, allowlist intersection | Host authentication and one-use approval consumption |
| Project evidence and operating system | Out-of-scope reads or unexpected execution | Local roots or byte snapshots, path validation, regular file checks, byte limits, inert parsers | Read-only snapshots for mutable or hostile workspaces |
| Model and private project data | A credential or private prompt leaves the machine | Fixed messages with enumerated rule IDs and counts | Provider policy and endpoint ownership |
| Mobile device and desktop | Stale or replayed request | Trusted device state and local confirmation gate | Production enrollment, nonce storage and revocation propagation |
| Optional memory and project boundary | Cross-task disclosure or stale retention | Project, agent and task keys, enumerated states, expiry and revisions | Filesystem access control, backup lifecycle and at-rest protection |
| Dependency data and advisory service | Unsupported applicability claim or sensitive package disclosure | Exact coordinates, scoped provider, curated offline interval, partial status | Source currency, aliases and actual installed version |
| Dashboard and security operator | A synthetic event is treated as a live incident | Evidence status, provenance, verification outcomes and limitations | Production UI rendering and accessibility |

The threat-model mode accepts named assets and endpoints in a `boundaries` array. The six boolean fields `authenticated`, `integrity`, `audited`, `encrypted`, `bounded` and `authorized` describe existing controls. Explicit gaps produce evidence-linked STRIDE concerns. Unspecified controls require further evidence. The file and boundary index let the reviewer identify the affected asset locally. The Android-to-desktop example is in [the architecture fixture](../sentinel/samples/model/architecture.json).

The reference index identifies the selected secure development and threat-modeling sources. These checks offer architecture review coverage. Formal compliance and deployed control effectiveness need independent assessment. [NIST SSDF 1.1](https://csrc.nist.gov/pubs/sp/800/218/final) · [Microsoft STRIDE categories](https://learn.microsoft.com/en-us/azure/security/develop/threat-modeling-tool-threats)
