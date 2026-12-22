# Architecture and recovery point

**IMPLEMENTED AND LIVE VERIFIED** for source inventory, active shortcut target and archive integrity.

The desktop shortcut launches Python's windowed executable with main.py in Jarvis_Upgraded. Startup passes through the single-instance guard, rotating diagnostics, outbound network controls, JarvisUI and a JarvisLive worker. The new Qt tray and bar attach to that same UI and runner. The full dashboard remains available.

| Area | Active path and overlap |
|---|---|
| Conversation | main.py → JarvisLive → Gemini Live audio and tools. Text and offline requests use core/brain.py. The existing router, OmniRoute compatibility wrapper and provider adapters remain. |
| Voice | core/audio_devices, core/voice_gate, core/output_meter and offline_speech. The dashboard's older push-to-talk handles live sessions. The bar has a separate activation gesture and uses the same physical input callback. |
| Work | core/command_router and work_queue handle deterministic steps. Brain invokes tool_bus and tool_runtime, with permissions, confirmation, audit, operation_guard and self_healing. Existing task_engine and PRIME projects track longer work. |
| Specialists | core/prime/registry, desktop, runtime, worker, projects and sibling Agents packages. ATLAS is in a directory spelled ALTAS. PRIME is the coordinator. The CLI and worker are separate entry points. |
| Learning | memory/config_manager, memory_manager and retrieval, app_memory, app_index, file_index and core/skills recorder, store, engine and runner. The skill hook helper is a subprocess. |
| Screen | ultimate/panel, orb_chat, copilot and new bar. computer_observer and screen_reader provide Windows control and OCR support. Air Cursor, the camera service and the Freefall adapter remain independent opt-in capabilities. |
| Other surfaces | dashboard/server.py, Android phone relay, anywhere gateway and command-line entry point, optional local API, plugins, integrations and tools. These remain distinct from the desktop command bar. |

[Inventory](ultimate-20261221-1949/inventory.json) records script entry points, module counts and no parse errors. Setup scripts, diagnostics, evaluations, historical backups and standalone agent CLIs are separate from normal desktop startup. Static references cannot prove that a dynamically loaded tool is unused. I retained those implementations and pre-existing edits.

The [source backup](../backups/ultimate-20261221-1949-source.zip) was created before editing, contains 753 files and passed a ZIP integrity check. It excludes credentials, personal state, third-party binaries and models. [Baseline test output](ultimate-20261221-1949/baseline.txt) records 2,007 passes and one pre-existing skip.

[JARVIS Ultimate · 21 December 2026 · Setup and rollback](14_SETUP_AND_ROLLBACK.md) · [Limitations](13_REMAINING_LIMITATIONS.md)
