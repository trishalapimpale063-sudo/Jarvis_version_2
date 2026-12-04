# Visual Hub integration

**VERIFIED at the document parser** for the existing JARVIS Visual Hub. The read-only reference is `D:\Jarvis_Upgraded\ultimate\visual_spec.py`. Its Visual.parse method accepted MUSE-generated chart, map and flowchart documents. Negative cases exercise a bad chart length, a self-link and an unsupported resource field.

Submit a visual-hub task with a native document, or supply a brief with a journey for a proposed flowchart. Read `calculations[0].inputs.visual_hub.document`. The outer MUSE object includes schema version, source, accessibility description, intended controls and validation status. Pass only the inner document, serialized as JSON, to Visual.parse.

The native format has kind, title, labels, links, values and explanation. Charts contain at most 16 categories, one finite bounded value per category and no links. Diagrams support 24 labels and 48 unique directed edges between valid, distinct indices. Native documents cannot supply executable or external resource fields. See [the map example](../examples/hub-map.json).

The installed widget implements pan, zoom and fit. Its desktop UI and production dispatcher were outside the independent test run. Scene descriptions and reactive signals use separate MUSE schemas. A host renderer and event binding are required before those can become interactive Visual Hub features.
