# Dependency security

The offline auditor reads manifests and package metadata in the approved evidence set. It never installs the inspected packages. The inventory records ecosystem, name, declared requirement, exact numeric version when known, relationship, conditional declaration and advisory disposition.

| Evidence | Supported subset |
|---|---|
| Python | Basic requirements declarations, PEP 621 project dependencies, Poetry and uv package records, Pipfile.lock groups, selected installed dist-info METADATA |
| JavaScript | package.json dependency groups, npm lockfile package entries and older nested dependencies, literal Yarn and pnpm lock entries |
| Android | Literal Maven coordinates in selected Gradle and Kotlin Gradle declarations |

The built-in snapshot contains **one** verified record. OSV's PyPI ecosystem interval for PYSEC-2021-108 starts at urllib3 1.25.4 and ends immediately before 1.26.5. The fixture declares 1.26.4. The offline result identifies the affected declared version, advisory aliases, interval, first fixed release and a compatibility test before any change. Fixed and below-range controls are tested separately. [OSV record](https://osv.dev/vulnerability/PYSEC-2021-108)

A matching exact final release can establish a confirmed affected version in a declaration. An unresolved range, environment marker or prerelease can require a potential classification. An exact version outside the stored interval is marked `NOT_APPLICABLE` for that record. Unresolved versions of other packages are marked `UNKNOWN_INSTALLED_VERSION`. `NO_MATCH_IN_SNAPSHOT` reports only the result of checking the local extract. Package installation, environment-marker evaluation, call-path reachability and availability of other advisories require separate evidence.

## Optional live lookup

```powershell
python -m sentinel --mode dependencies --input sentinel/samples/dependencies/requirements.txt --osv PyPI:urllib3:1.26.4
```

This command authorizes disclosure of that public coordinate. The adapter queries the fixed OSV endpoint, caps response size and call count, and caches results only in its instance. It retains allowlisted advisory IDs, structured range events and recognized versioned CVSS vectors where available. Published vectors keep their source. The agent assigns its own evidence status to the local observation. Pagination, unavailable providers, exhausted budgets and coordinates outside the approved set remain visible in the result. The live smoke test on 2 December 2026 queried the declared fixture and retained 22 returned records. The live count can change. [OSV query specification](https://google.github.io/osv.dev/post-v1-query/)

The offline extract adapts identifiers, dates and affected boundaries from the Python Packaging Authority advisory database. The local risk, remediation and verification text was written for SENTINEL. [Source and attribution](https://github.com/pypa/advisory-database/blob/main/vulns/urllib3/PYSEC-2021-108.yaml) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Variable Gradle versions, workspace links, transitive resolution from direct manifests, full PEP 440 and SemVer range solving, all lockfile dialects and VCS requirements are outside the verified parser subset. Complex inputs can yield an incomplete inventory. Prefer the resolved release lock and deployment metadata. There is no automatic upgrade path.
