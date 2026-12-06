# Local-only mode (WP-007)

## Turning it on and off

The setting is `ai_mode` in the desktop settings file (`Jarvis_Upgraded/config/api_keys.json`, a local, git-ignored
file):

```json
"ai_mode": "local_only"
```

Use `"cloud"`, or remove the line, for today's behaviour. **Restart JARVIS after changing it.** A voice session that
is already open is not closed by a change at run time.

Safe defaults:
- A missing settings file (fresh install) means `cloud`.
- An **unreadable** settings file, or any value JARVIS does not recognise (a typo, or `"hybrid"`, which arrives with
  the Phase 2 router), means `local_only`.

### Allowing specific things

| Setting | Example | Effect |
|---|---|---|
| `local_only_allow` | `["192.168.1.20", "192.168.1.30:8000", "127.0.0.1:1234"]` | Lets JARVIS reach these addresses. IP addresses only, optionally with a port. Hostnames are ignored, with a log line. |
| `local_only_allow_tools` | `["send_message"]` | Lets these internet tools run anyway |

Ollama on this PC (`127.0.0.1:11434`) is always allowed. **Other services on this PC are not**, because proxies
(Clash, Fiddler, a system proxy) and gateways such as OmniRoute listen locally but forward to the internet. Name a
genuinely local server (for example LM Studio on `127.0.0.1:1234`) in `local_only_allow`.

## What stops in local-only mode

| Feature | Behaviour |
|---|---|
| Text answers from cloud models (Gemini, OpenAI, DeepSeek, Anthropic, OmniRoute) | Refused before any connection; JARVIS says local-only mode is on |
| Real-time voice (Gemini Live) | Does not connect; the badge shows offline and the log says why |
| Internet tools: web search, weather, flights, YouTube, music and video playback (`play_media`), all e-mail tools, messaging, all browser-control tools, game updates | Refused with a reason before they run |
| Specialist online research (ORACLE "online", `cli --online`) | Refused by the host before the specialist starts |
| Handing a web address or an app link (`spotify:`, `whatsapp://`, `msteams:` and similar) or an internet shortcut (`.url`) to the browser or the shell, for example the weather or Spotify fallbacks | Refused. Local targets such as files, folders, `ms-settings:` and `shell:` still open. |
| Child processes that download or connect (`pip install`, `curl`, `git clone https://…`, `Invoke-WebRequest`) | Refused |
| Phone dashboard and JARVIS Anywhere | Not started: they send the conversation to another device |
| Anything else in the JARVIS process that tries to connect out | The connection is refused |

## What keeps working

- Deterministic tools and quick answers, desktop control, files, Windows OCR, Air Cursor, reminders and notes.
- The ten specialists' deterministic analyses, without models or online access.
- Local models on Ollama (PRIME `--local-model` / `--auto-local`).
- Opening local files and folders, and local child processes such as the specialists' workers.

## Limits (honest list)

- The network block works inside the JARVIS Python process and at the feature level. Native code that does its own
  networking, and asyncio connections to IP literals on Windows, are not seen by the audit hook. The known case
  (DuckDuckGo search) is refused at the feature level.
- No voice in local-only mode until local speech-to-text and text-to-speech arrive (Phase 2).
- The general UI tool (`ui_task`) can still type into a browser window you name; it is not refused.
- No settings-UI toggle yet.

## How it is tested

`Jarvis_Upgraded/tests/test_local_only_mode.py` has 88 tests. No test touches the network or opens a browser.
Mutation-checked: each of 13 safeguards, disabled on its own, makes at least one test fail.
