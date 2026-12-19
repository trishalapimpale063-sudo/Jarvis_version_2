# Freefall mode: the Freefall agent runs your desktop

Updated 17 December 2026. This replaces the earlier one-window Freefall panel and Skydive, which were removed (backup in
`Jarvis_Upgraded/backups/pre-freefall-agent-20261217/`).

## Use it

| Say or type | What happens |
|---|---|
| “Hey Jarvis, initialize my free fall” | Freefall mode turns on. JARVIS keeps listening as usual. |
| Anything to do on the computer | Freefall does it on the whole desktop with the real mouse and keyboard. Several things in one request are fine: “open Chrome and search the weather in Pune, then open Notepad and write a shopping list”. |
| Another request while it works | It waits its turn (up to 8 waiting). |
| “Free fall status” | What it is doing and how many tasks are waiting. |
| “Cancel this task” | Stops only the current task. |
| **Esc twice** | Freefall's own stop switch: stops the task at once. |
| “Stop free fall” | Freefall mode turns off; JARVIS uses its own tools again. |

The **Freefall** button in the Voice orb sidebar and **Freefall on / off** in the Ultimate menu do the same.

Progress appears in the activity log (`Freefall · click "Search"`), the result appears in the chat, and JARVIS says it in one sentence (not in silent mode). Questions you ask are still answered by JARVIS itself.

**Leave the mouse and keyboard alone while a task runs.** Freefall treats your input as taking over and pauses.

## Safety

- **Confirmations.** Before sending, deleting, paying, entering credentials, or pressing Return when it cannot tell what has focus, Freefall asks. JARVIS shows its confirmation card; click **Confirm** or **Deny**. No answer within 55 seconds is a no.
- **One thing moving the mouse.** While the mode is on, JARVIS's own desktop tools (open app, click, type, browser, send message …) do not run. The request goes to Freefall instead, in your own words.
- **Your key.** Your Gemini key (or OpenAI or Claude key) is passed to the Freefall process in its environment only. It is never put on its command line, in a file or in a log.
- **Screen frames** go to the model that plans, Gemini 3.1 Flash Lite by default. Each run's record is in `Jarvis_Upgraded/logs/freefall-runs/`.

## What is installed

- `Jarvis_Upgraded/freefall/` is the Freefall repo (github.com/walidboulanouar/freefall, MIT), release v0.3.0, **unmodified**.
- `Jarvis_Upgraded/freefall_env/` is its own Python environment, so its pinned packages never mix with JARVIS's.
- Both are left out of git. On a new laptop, `SETUP_NEW_LAPTOP.bat` installs them, or run this by hand:

```powershell
Set-Location D:\JARVIS_ECOSYSTEM\Jarvis_Upgraded
powershell -ExecutionPolicy Bypass -File tools\install_freefall.ps1
```

JARVIS runs Freefall's own Windows agent (`freefall run --live`) for each task. Freefall describes its Windows support as an experimental CLI: expect rough edges in some apps.

## Settings

Optional, in `Jarvis_Upgraded/config/api_keys.json`:

```json
"freefall": {"provider": "gemini:gemini-3.1-flash-lite", "decider": "local", "max_turns": 25}
```

- **provider:** any Freefall model, such as `gemini:gemini-3-flash-preview` or `openai:<model>`. The default uses your Gemini key.
- **decider:** Freefall's safety checker. `local` runs offline.
- **max_turns:** how many look-and-act rounds one task may use.
