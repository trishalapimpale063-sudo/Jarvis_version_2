# Desktop change record

Paths are relative to Jarvis_Upgraded. The original engineering work began at outer revision 722d8ef. The later interface work was applied to a checkout with newer routing, provider, safety and specialist changes. This record covers the work described in the reports. The checkout also contains unrelated changes.

## Specialist projects no longer stop early (22 Dec 2026)

A project such as "build the UI for…" sometimes ended as PARTIAL with steps never run (2 of 9 trial runs). Windows refuses to replace a file while another program has it open (WinError 5), and one refused save of the project's progress ended the project.

- **Fix** (`core/prime/artifacts.py`): the save is tried up to five times over half a second, as `memory/safe_store.py` already does. A file that stays locked is still reported as an error, and the last good copy is kept.
- **Checked**: 33 project runs, none stopped early. Windows refused 3 saves in those runs, and each went through on a later try within 57 ms. Two new tests in `tests/test_prime_repair.py`. Full suite: 2,069 passed, 1 skipped.

## Voice enrolment, and the Hey Jarvis wake word working (21 Dec 2026)

The JARVIS Ultimate upgrade was built earlier today by another tool: the Ctrl+Space command bar, silent mode, Chrome profiles and the rest. Its 14 reports are in `reports/`. Rerunning the whole suite independently gave the same result: 2,035 passed, 1 skipped. The one microphone feature it left unbuilt was voice enrolment, and that is added here.

- **Enrol** (`core/voice_print.py`, `ultimate/command_bar.py`): type "enrol my voice" in the bar, or go to Command settings → My voice. Then hold the shortcut four times and read the sentence shown.
- **Effect**: a command in a clearly different voice is shown with "That didn't sound like your enrolled voice. Press Enter to run it" and is not run automatically. Stop, quiet and cancel phrases still work for anyone. With no enrolment, nothing changes.
- **Stored**: about 120 numbers in `config/voice_print.json`, no audio. Delete them with "forget my voice".
- **Checked**: 6 new tests. A simulated accuracy test used Windows voices: 5,400 comparisons with noise, echo and distance (`reports/voice-print-20261221/`).
- **Not checked**: your own voice. It is not security, and people of similar pitch and build will match each other.

**Hey Jarvis wake word, installed at the owner's request.** The packages added were openwakeword 0.6.0, onnxruntime 1.32.0, scipy 1.18.1 and scikit-learn 1.10.0, plus about 9 MB of models. Installing it exposed two bugs in `core/wake_word.py` that nobody could have seen while the model was missing:
- One "Hey Jarvis" fired the detector 20–22 times.
- Going back to sleep woke JARVIS again at once with nobody speaking, so wake mode would never have stayed asleep.

Both are fixed: the model is cleared at each detection and again at each sleep. Checked with synthetic speech: 72 of 72 wake phrases detected, 1 detection per phrase, 0 wakes after sleep, and 0 of 158 sentences without the name woke it. Plain "Jarvis" also wakes it. Restart JARVIS before choosing Command settings → Listening → Wake word. Evidence: `reports/wake-word-20261221/`.

## Noisy exhibition hall: laptop microphone, answers that are not cancelled (20 Dec 2026)

Bluetooth earbuds as the microphone were built, tried live for an hour and **removed at the owner's request**: they dropped out, took about 1.5 s to start after unmuting, and did not solve the real fault below. The microphone is the laptop's own again.

- **Answers were cancelled by noise** (`main.py`): by default any new sound makes Gemini drop the answer it is preparing. In the hall that happened about 30 times in ten minutes, so JARVIS seemed dead. Gemini is now told that activity never interrupts, and the microphone holds back from the moment a request is understood until the answer starts (8 s at most). A sentence still being spoken goes on. The stop button, or a voice clearly above the room, still interrupts.
- **Wrong language** (`core/languages.py`): Gemini guessed the language of each sentence and wrote English and Hindi down as Portuguese and Spanish ("tá", "justo en mi you could…"). It is now told to expect Indian English, Hindi or Kannada, and to ask again instead of acting on a fragment. If the server refuses these settings, JARVIS reconnects without them.
- **More range**: the Windows level of the laptop's microphone was raised by 6 dB (52% to 77%) on this PC. It is a Windows setting, not code.
- **Email loop** (`actions/email_control.py`): without Outlook, the Gmail search opened in Windows' default browser (Edge) while Gmail was signed in on Chrome; JARVIS reopened and reread windows for 94 s. It now opens in the preferred browser and is read once.
- **Log flood**: a NumPy warning printed inside every microphone callback (2,389 times in 90 s) is silenced.
- **Checked**: the real microphone loop on the real laptop microphone in the hall (no Gemini): speech sent, nothing sent or cancelled in a 12 s wait for an answer. **Not checked**: a spoken request answered by Gemini with these settings. The hall's network is slow (upload 19-148 KB/s, live speech needs about 47), and people talking beside the laptop are still heard. Tests: `tests/test_noisy_hall.py`, `tests/test_voice_real_paths.py`.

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

## Windows cursor and responsiveness

- “Initialize my free fall” opens the native D-drive [cursor app](FREEFALL_WINDOWS.md). JARVIS pauses its microphone until the app closes.
- Slow answers: an account with no credit (OpenAI 429 "no credits remaining") is skipped for an hour instead of failing before every answer; Gemini is never given a deadline under its 10 s minimum (that error cascaded through five models and put each in cooldown).
- Typing and window lag: the activity log writes whole lines (it typed one character every 6 ms and fell 89 lines behind in 8 s); a streaming reply updates its text in place instead of rebuilding every block (about 7× faster); the screen agent gives up after 60 s instead of 100 s and sends lighter screenshots.

## Council debate, long tasks, silent mode and new providers (17 Dec 2026)

- LLM Council: every keyed provider gets a seat (up to six). New debate round: each member criticises the others' anonymous answers and revises its own before ranking. The result is a comparison table plus the best single answer. New triggers: `#council`, `@council`, `/council`, `[council]`, “LLM council: …” and “Make LLM council …”.
- Long tasks (`core/long_task.py`, `long_task` tool): goal → checked parts → second-model plan review → each part planned against the real tools and run by the task engine. One re-plan per failed part. Resume, status and cancel. Finished plans become examples. `tools/long_task_bench.py` tunes the breakdown settings on the owner's keys.
- Silent mode (`core/silent.py`, `silent_mode` tool): “please be silent and work as I say” keeps listening and running tools but drops the voice audio, spoken summaries and offline speech. Replies stay as text.
- Providers: NVIDIA Nemotron 3 Ultra and Kimi K3.1 Pro (Moonshot or NVIDIA key), with setup fields, key checks, Integrations entries and text-only routing.

## App memory and multi-step research

- Added a sidebar control for local activity totals, frequently used app pairs, pause and deletion. The commands “What apps do I use most?” and “Open my usual browser” use this memory.
- Separated Google search subjects from instructions to visit sites and summarize. The reader checks public HTTPS pages, gathers distinct sources and can use a locally installed Ollama model to summarize the passages.
- Added progress, cancellation, reviewed source links and a guard against repeating the same batch of live voice actions. The microphone test restores the previous tool registry on exit.
- Fixed a crash during cleanup of closed themed windows by releasing the saved widget styles through a weakly connected Qt callback.

See the [guide](APP_MEMORY_AND_TASKS.md) for commands, storage and limits.

## Screen reading and control selection

- The desktop reader uses a second pass for small type when available. Visible control labels supplement OCR. Fresh window, ownership and pixel checks protect screen clicks. Model points outside the image and unsupported claims of success fail verification.
- Native Windows clicks and learned actions use the same reader. The recorder and runner can compare window signatures again. Reused IDs with changed labels and ambiguous learned targets stop playback.
- Added the offline benchmark in `tools/screen_accuracy.py`, the Windows fixture in `tools/screen_window_smoke.py`, and regression coverage in `tests/test_screen_accuracy.py`.

## Chat management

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
