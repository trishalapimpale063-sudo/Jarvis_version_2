# Assets, memory and revision history

A host provides named, task-local byte snapshots. The agent hashes and inspects them before adding references to a package. The CLI resolves each selected file inside an authorized workspace and reads a bounded snapshot. The reference inspector records the supplied name, SHA-256, format, bytes and available dimensions. Within-task duplicates and cross-registration duplicates share a content digest.

| Input | Inspection |
|---|---|
| PNG, JPEG, WebP | Decode a bounded single frame, measure dimensions, sample opaque colors and estimate the foreground on suitable backgrounds |
| SVG | Parse bounded static geometry and text under an element and attribute allowlist |
| WOFF, WOFF2 | Inspect container header and table count for inventory; no font loading |
| GLB | Inspect a bounded glTF 2 binary container with embedded data, reject external URIs and extensions |
| Timeline JSON | Validate against the MUSE motion schema |

Use asset_registry with the approved snapshot name, license statement and authorized use. It records project, digest, metadata, version and registration time in SQLite. Asset history returns up to 64 recent revisions. Registration time is the time the record was made. Original file creation time is unavailable from a byte snapshot. License text records the caller's assertion.

A Store points to a host-owned private directory. Local exports have unique content-addressed names under a project-derived directory. An identical export reuses verified bytes. Atomic linking publishes a complete file. Original assets remain in the caller's custody. Exporting an optimized PNG creates a separate artifact.

Memory is optional. Reading, writing and deleting require both tool authorization and an approved record ID. Versioned records have a project, kind, ID, provenance, expected previous version and expiration. Retention is 1–365 days, with at most 32 live versions and 2 MB per record. Expired entries are removed on the next record operation. Review returns JSON history suitable for export. Deletion removes all saved versions of one approved memory ID. A design is stored separately from preference memory.

A task that requests a memory ID can apply approved brand name, palette, language and preference defaults. The explicit current brief wins. The output records which approved version was used. Stored memory text is kept out of model prompts by this workflow. An artifact store needs OS access controls and a host lifecycle policy for eventual artifact deletion.
