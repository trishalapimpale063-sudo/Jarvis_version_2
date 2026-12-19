# Desktop change record

Paths are relative to Jarvis_Upgraded. The original engineering work began at outer revision 722d8ef. The later interface work was applied to a checkout with newer routing, provider, safety and specialist changes. This record covers the work described in the reports. The checkout also contains unrelated changes.

## Faster everyday tasks (19 Dec 2026)

From the 19 Dec log: WhatsApp was reported "not installed" while it was still starting, its search typed into the loading screen, "open YouTube" failed, and YouTube play took 10.5 s and ended unverified. Measured before/after: [task-speed-20261219.json](engineering-evidence/task-speed-20261219.json).

- **Websites by name or address** (`core/sites.py`, new): 35 known sites (YouTube, Google, Amazon.in, Flipkart, GitHub, Gmail, Maps, Instagram…). "Search X on YouTube / Amazon / Flipkart / Google" opens the site's own results page and checks the browser tab title: 0.9–2.2 s live, with no screenshot and no model call. Before, it waited up to 14 s for a "YouTube app" window and then used the vision agent. "Open YouTube", "go to github.com" and "visit amazon" open the site. A website opened because no app has that name now reads as done, not failed.
- **Chrome profile picker** (`core/app_index.py`, `actions/open_app.py`): with several profiles, Chrome and Edge start on the last-used one. "Open Chrome with rohan profile" picks that one, an unknown name is asked about, and "in incognito" opens a private window. On 18 Dec the screen agent spent 141 s on the picker.
- **WhatsApp** (`core/app_driver.py`): it gets up to 30 s to show its window (it took more than 14 s) and is not waited for at all when it isn't installed. Search starts only once the chat list shows, not on the loading screen. Live search with the window open: 2.2 s.
- **YouTube play** (`actions/media_player.py`): Windows' media state is polled instead of fixed sleeps. "k" is pressed only when Windows says this video is paused; before, it could pause a video that had just started. A browser that starts playing after the open (often an ad) counts as started. Live: 3.4 s and 5.0 s, both playing.
- **App index**: a name that isn't installed no longer rescans the whole catalogue (about 3 s) more than once every two minutes, and never for website names.
- **Typed commands** (`core/command_router.py`): "search flipkart for running shoes", "go to github.com", "open chrome with rohan profile" run without a model.
- **Tools**: `tools/task_speed_check.py` times these tasks on this PC and closes the tabs it opened, without sending anything. `tools/whatsapp_perf.py` runs again after the screen-reader changes.
- **Tests**: `tests/test_fast_tasks.py` (68 cases, no real screen). A deliberate return of the old "pause by mistake" and "wait for an app that is not installed" behaviour fails 3 of them.

## Freefall mode fix from real use (18 Dec 2026)

- “Freefall is on. Tell me what to do…” was read as a failed tool call, because “tell me” is on JARVIS's list of failure words. The voice model was told the start had failed and called it twice more. Freefall replies now carry their own outcome (`core/freefall_agent.Reply` and `result`). A task handed to Freefall is never re-read for failure words.
- The sidebar Freefall button didn't show that Freefall was on, so a click turned it off. That is the likely cause of Freefall mode ending at 07:02 on 18 Dec, after which JARVIS's own tools opened Chrome and clicked the profile menu ten times. While Freefall mode is on, the button now reads “Freefall · on (click to stop)” and the status line shows “Freefall on”.

## Freefall mode replaces the Freefall panel and Skydive; lag fixes (17 Dec 2026, later)

- Removed Skydive and the one-window Freefall panel (code, sidebar buttons, menu items, shortcut, desktop shortcut to the Recycle Bin); backup in `backups/pre-freefall-agent-20261217/`.
- Freefall cloned unmodified (v0.3.0) into `Jarvis_Upgraded/freefall` with its own `freefall_env`. “Initialize my free fall” turns on Freefall mode (`core/freefall_agent.py`): each request runs Freefall's own Windows agent (`freefall run --live`) on the whole desktop, queued one after another; desktop tools hand requests to it through `core/tool_runtime.py`; its confirmations use JARVIS's card. See [Freefall mode](FREEFALL_WINDOWS.md).
- Slow answers: an account with no credit (OpenAI 429 "no credits remaining") is skipped for an hour instead of failing before every answer; Gemini is never given a deadline under its 10 s minimum (that error cascaded through five models and put each in cooldown).
- Typing and window lag: the activity log writes whole lines (it typed one character every 6 ms and fell 89 lines behind in 8 s); a streaming reply updates its text in place instead of rebuilding every block (about 7× faster); the screen agent gives up after 60 s instead of 100 s and sends lighter screenshots.

## Voice Freefall, council debate, long tasks, silent mode and new providers (17 Dec 2026)

- “Hey Jarvis, start free fall” starts a Freefall session on the app in front, or on a named app, with voice on. Typed chat and the new `freefall` tool share `ultimate/freefall_window.py::quick_start`. The Freefall clone stays unmodified at 0.3.0. See the [guide](VOICE_COMMANDS_DEC17.md).
- LLM Council: every keyed provider gets a seat (up to six). New debate round: each member criticises the others' anonymous answers and revises its own before ranking. The result is a comparison table plus the best single answer. New triggers: `#council`, `@council`, `/council`, `[council]`, “LLM council: …” and “Make LLM council …”.
- Long tasks (`core/long_task.py`, `long_task` tool): goal → checked parts → second-model plan review → each part planned against the real tools and run by the task engine. One re-plan per failed part. Resume, status and cancel. Finished plans become examples. `tools/long_task_bench.py` tunes the breakdown settings on the owner's keys.
- Silent mode (`core/silent.py`, `silent_mode` tool): “please be silent and work as I say” keeps listening and running tools but drops the voice audio, spoken summaries and offline speech. Replies stay as text.
- Providers: NVIDIA Nemotron 3 Ultra and Kimi K3.1 Pro (Moonshot or NVIDIA key), with setup fields, key checks, Integrations entries and text-only routing.

## Freefall desktop sessions

- Added a [Freefall panel](FREEFALL_WINDOWS.md) to the sidebar and Tools menu, plus a standalone Windows shortcut. The opening state leaves the microphone, capture and control off.
- Connected Freefall's planner to local Ollama vision, native control matching and Windows UI Automation in one shared window. Guide highlights and explains. Drive runs supported actions with fresh target checks and stops on user takeover.
- Added continuous local English speech recognition with an assistant-name wake phrase, optional Windows spoken replies, and microphone handover. Stop, closing the panel and double Esc end the session.

## App memory and multi-step research

- Added a sidebar control for local activity totals, frequently used app pairs, pause and deletion. The commands “What apps do I use most?” and “Open my usual browser” use this memory.
- Installed Freefall 0.3.0 in a separate virtual environment on this laptop. Its MIT-licensed SQLite task store tracks supported requests in order and remembers unfinished research topics. See [third-party notices](THIRD_PARTY_NOTICES.md).
- Separated Google search subjects from instructions to visit sites and summarize. The reader checks public HTTPS pages, gathers distinct sources and can use a locally installed Ollama model to summarize the passages.
- Added progress, cancellation, reviewed source links and a guard against repeating the same batch of live voice actions. The microphone test restores the previous tool registry on exit.
- Fixed a crash during cleanup of closed themed windows by releasing the saved widget styles through a weakly connected Qt callback.

See the [guide](APP_MEMORY_AND_TASKS.md) for commands, storage and limits.

## Screen reading and control selection

- Skydive and desktop targeting now share the label, control type, order, direction and nearby-label matcher in `core/screen_targets.py`. Skydive lists ambiguous matches and checks the selected identity again before applying a step.
- **Read window** in Skydive uses Windows OCR on a single selected window. A filtered list and fresh pixel check support highlighting. The optional lookup for missing labels resets with the window selection. See the [guide](SKYDIVE.md).
- The desktop reader uses a second pass for small type when available. Visible control labels supplement OCR. Fresh window, ownership and pixel checks protect screen clicks. Model points outside the image and unsupported claims of success fail verification.
- Native Windows clicks and learned actions use the same reader. The recorder and runner can compare window signatures again. Reused IDs with changed labels and ambiguous learned targets stop playback.
- Added the offline benchmark in `tools/screen_accuracy.py`, the separate Windows fixture in `tools/screen_window_smoke.py`, and regression coverage in `tests/test_screen_accuracy.py` and `tests/test_skydive.py`.

## Freefall navigation in Skydive

- Added six local controls for scrolling, tab navigation and zoom. Typed and dictated commands use the same window-scoped checks and individual approvals. [The guide](SKYDIVE.md#freefall-navigation-commands) includes follow-ups and multi-step examples.
- Adapted Freefall’s MIT-licensed command grammar. App controls are discovered with Windows UI Automation and rechecked immediately before an approved change. The interface distinguishes confirmed changes from requests the app cannot verify.

## Windows Skydive and chat management

- [Skydive and chat history](SKYDIVE.md) covers the floating panel, optional local hints and speech, window permissions, reviewed actions, shortcuts and limits. The panel is available from the Voice orb sidebar and the tools menu in other presets.
- The sidebar now searches saved questions and replies, reopens a chat, and offers a trash button with a confirmation prompt. Deletion checks for changes and refreshes the recovery copy. Existing ungrouped questions stay paired with the replies that follow them.

## Voice orb and assistant name

- `ultimate/orb_chat.py`, `ultimate/voice_orb.py`, `ultimate/canvas.py`, `ultimate/panel.py` and `ultimate/preferences.py` add the blue and white sphere, animated landing view, suggested prompts, collapsible navigation, composer transition, message styling and waiting dots. The animation uses Qt and the existing audio state. Existing presets remain selectable.
- `ui.py`, `ui_extras.py` and `ultimate/agents.py` connect the preset to live chat widgets, settings, dialog headings, history and specialist selection. The installed presentation preference was changed from Original HUD to Voice orb, retaining Low power. New settings default to Voice orb.
- `core/assistant_identity.py`, `core/brain.py`, `core/quick_answers.py`, `core/prompt.txt` and `main.py` share the saved name, answer common identity questions locally and rebuild Live instructions after a change. A blank name restores JARVIS. Transcript text remains untouched.
- `tests/test_orb_chat.py` exercises the Qt save flow, prompts, restart, agent switching, history, waiting and completion, motion settings and multilingual names. `core/safety/file_policy.py` handles single-slash Windows roots. `tests/test_knowledge_base.py` writes its Unicode fixture as UTF-8. `tools/engineering_native.py` supplies peer manifests to an isolated CHRONOS run.

## Reliability and protocol repairs

- `actions/code_helper.py`, `actions/dev_agent.py`, `core/process_result.py` and `core/tool_result.py` preserve subprocess evidence and distinguish permission, attempt, exit and verification. The approval path checks which file was approved and whether it changed.
- `core/action_loader.py`, `core/plugin_loader.py`, `core/tool_bus.py`, `core/tool_runtime.py` and `core/confirm.py` retain evidence through text-compatible adapters and confirmation. `core/tool_schema.py` and `core/orchestrator.py` check declared constraints, dependencies and references before dispatch.
- `actions/code_workspace.py` and `core/edit_transaction.py` compose edits in order, record original bytes and new paths, detect competing edits and recover a partial publish. `core/task_engine.py` and `core/operation_guard.py` propagate cancellation and limit overlapping changes.
- `core/prime/router.py`, `core/prime/projects.py`, `core/prime/desktop.py`, `core/brain.py`, `core/quick_answers.py` and `main.py` separate questions from execution and support direct study answers and selected mixed-language requests.
- `core/prime/sdk.py`, `core/prime/runtime.py` and `core/prime/registry.py` validate references and usage, restrict sharing and report incompatible packages. `core/llm_router.py` and `core/providers/anthropic_provider.py` reject unsafe structured arguments and carry remaining time into fallback.

## Evidence

- `tests/test_agent_core.py`, `tests/test_engineering_upgrade.py` and `tests/fixtures/engineering_routes.json` cover the reliability defects, unchanged routes, direct answers and failure cases.
- `tools/domain_cases.py`, `tools/domain_benchmark.py`, `tools/engineering_native_cases.py`, `tools/engineering_native.py`, `tools/engineering_integration.py`, `tools/engineering_routes.py`, `tools/engineering_performance.py` and `tools/engineering_shortcut.py` produce the records under [engineering-evidence](engineering-evidence/). `tools/review_specialist.py` compares reviewed and candidate digests.
- The [engineering plan](ENGINEERING_UPGRADE_PLAN.md) indexes reports, commands and the evidence needed to interpret results.
