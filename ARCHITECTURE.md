# JARVIS Version 2 architecture

The installed desktop shortcut targets the Windows GUI Python interpreter with Jarvis_Upgraded/main.py as its argument. The working directory is the desktop application folder. The main process acquires a single-instance mutex, installs diagnostics, creates a PyQt window and starts the voice supervisor after setup. Typed chat, microphone transcripts and approved remote commands have different entry points.

| Stage | Implemented path | Decision or boundary |
|---|---|---|
| Input | ui.py, main.py, core/brain.py, anywhere/gateway.py | Chat enters Brain.handle. Voice uses the current transcript for specialist consultation. The remote gateway has its own capability and identity checks. |
| Intent | core/quick_answers.py, core/command_router.py, core/intent.py | Local answers handle bounded arithmetic and selected study questions. Known application commands can bypass a model. Intent also identifies multi-step requests. |
| Specialist selection | core/prime/router.py, desktop.py | A named agent, an explicit project request, domain patterns, or local weighted word matching select a route. Uncertain matches can ask for clarification or return to the general brain. |
| Model selection | core/llm_router.py, core/providers/, core/prime/gateway.py | User preferences, capability filtering, cooldowns, model lists and fallback govern desktop calls. The specialist host only provides a gateway when granted. Deterministic runs require zero model calls. |
| Planning | core/orchestrator.py, core/task_engine.py | The planner checks schemas, step identities, upstream references and a directed acyclic graph before dispatch. The execution engine interpolates prior results and checks actual parameters at dispatch. |
| Activation | core/prime/registry.py, runtime.py, worker.py | Two copies of each manifest must agree. The approved source digest, version, tools and package entry point are checked. A fresh Python process loads the selected specialist. |
| Tools and permissions | core/tool_bus.py, core/tool_runtime.py, core/permissions.py, core/confirm.py | Registered actions and plugins pass through validation and the existing risk and confirmation policy. Several live-session tools are implemented directly in main.py. |
| Communication | core/prime/sdk.py, worker.py | Size-limited JSON frames carry requests, results and host-mediated requests for tools or a model. File grants belong to one specialist. Public peer summaries may be passed to NEXUS once. |
| Verification | core/tool_result.py, core/process_result.py, core/edit_transaction.py, core/prime/artifacts.py | Subprocess exits, test outcomes, byte hashes and project artifact receipts provide different types of evidence. A successful process exit alone cannot verify application behavior. |
| Synthesis | core/prime/synthesis.py | Results retain specialist names, cited source identifiers, assumptions and limitations. Comparable conflicting calculations appear as disagreements. |
| Recovery | core/task_engine.py, core/self_healing/, core/prime/projects.py | The engine persists step states. Interrupted mutations become uncertain. Project recovery uses stage receipts. New edit journals preserve originals and creation records. |
| Memory | memory/, integrations/credential_vault.py, core/diag_log.py | Desktop settings, chat, learned facts and connector credentials have different storage paths. The connector vault uses Windows DPAPI. The desktop diagnostics sink redacts common credential forms. |
| Resources | core/prime/sdk.py, runtime.py, core/llm_router.py | A parent task shares activation, time, concurrency, model-call, tool, token and spending allowances. The original desktop task system and specialist host retain separate budgets. |

Previously, build tools discarded exit codes, some callers converted empty output into success, workspace edits rebuilt each change from the same bytes and fallback attempts could reuse an entire timeout. The upgrade changes these boundaries in place. Protocol 1.0, provider ordering, plugin discovery, the GUI, voice entry point and memory formats remain compatible with the exercised callers. See REGRESSION_TEST_REPORT.md for the evidence behind each statement.

The two execution engines have distinct roles. TaskExecutionEngine operates desktop actions with side effects. PRIME runs bounded analytical workers. Persistent PRIME projects call both for staged delivery and recovery. The host intentionally does not start every specialist for an ordinary query.

## Desktop presentation and assistant identity

The Voice orb preset in ultimate/panel.py connects the existing chat area and composer to ultimate/orb_chat.py. The Qt canvas draws moving gradients and curved layers from ultimate/voice_orb.py using audio amplitude and assistant state. A separate transition moves the real editor, fades the heading and brings in the conversation. Waiting dots belong to the pending message and stop on content or completion. Other presets can reuse the same chat widgets.

Settings → Customize AI → Name of the bot stores the existing assistant_name preference. The shared rules in core/assistant_identity.py supply the default JARVIS and normalize display names. ui.py updates the window, chat, controls and open panels when a save succeeds. core/brain.py and core/quick_answers.py use the name for typed requests. main.py refreshes the cached name and requests a new Live session with updated instructions. Historical message bodies are preserved. The separate offline wake detector still uses its trained phrase.
