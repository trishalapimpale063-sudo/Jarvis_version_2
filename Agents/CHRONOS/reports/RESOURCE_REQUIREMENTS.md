# Resource requirements

The audited host runs Windows 11 Home Single Language, Python 3.13.14 and SQLite 3.50.4. Windows reported 14 logical processors and 16,664,707,072 bytes of physical memory. The workspace drive had 229,088,026,624 free bytes during the initial inspection. These figures describe the development machine and do not establish a minimum hardware requirement.

## Installed size

| Component | Measured logical bytes |
|---|---:|
| Universal CHRONOS 1.1.0 wheel | 58,622 |
| Installed CHRONOS package, including manifest and knowledge data | 162,357 |
| CHRONOS distribution metadata | 8,956 |
| Windows tzdata 2026.6 package | 514,283 |
| tzdata distribution metadata | 68,880 |
| Entire workspace environment, including launchers and optional contract-test libraries | 2,974,056 |

The workspace environment shares the existing interpreter. Figures sum file lengths at installation. Filesystem allocation, block overhead and the shared base interpreter are outside the comparison. Windows requires tzdata at runtime. The workspace also contains the optional jsonschema contract-test libraries so the nested peer validators run from this environment.

The default workspace policy permits one concurrent reference-queue attempt and grants no consumable units. An operator can configure slots, exclusive repository access, CPU or memory units, model concurrency, API calls and integer spending units. Renewables stay reserved through in-flight uncertainty. Every attempt consumes its reserved budget, including failed attempts. Runtime measurements and actual provider charges must come from trusted sources.

No scheduler service or separate model process is installed. For a recurring job, the host must invoke a due check. Storage growth depends on retained projects, attempts and audit events. See [measured database sizes](PERFORMANCE.md) and [retention behavior](PERSISTENCE_AND_RECOVERY.md).

