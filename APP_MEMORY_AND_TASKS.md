# App memory and multi-step research

Quit and reopen JARVIS once after updating. **App memory** appears above Freefall in the Voice orb sidebar. Other layouts can open it from **Tools**.

## Learn from everyday use

When learning is on, the desktop app checks which supported program is in front about every ten seconds. Estimates exclude locked sessions and more than 90 seconds of inactivity. Switching between windows of the same program counts as one visit. Leaving JARVIS running lets it learn as you work.

![App memory showing simulated activity](engineering-evidence/app-memory.png)

Try these in chat after using the apps a few times.

| Request | Result |
| --- | --- |
| “What apps do I use most?” | Shows up to eight supported apps ranked by approximate active time. |
| “What is my usual browser?” | Names the browser with the most active time among those visited at least twice. Ties need a named choice. |
| “Open my usual editor” | Uses the usual app launcher. Also supports browser, media player, notes app and PDF reader. |

Select an app in **App memory** to see the most common next app if the pairing has occurred twice and leads outright. The suggestion never launches anything automatically. **Forget selected** removes its totals and pairings. **Clear totals** removes all app counts. Turn learning off first if you want them to stay empty.

This is local preference learning. Model weights stay unchanged. The tracker uses a fixed list of 44 executable names in [app_memory.py](Jarvis_Upgraded/core/app_memory.py). It counts browser time without knowing which site or profile you use. It cannot distinguish private tabs. It stores seconds, visits and app-pair counts in `Jarvis_Upgraded/memory/app_usage.sqlite3`. The tracker never saves screenshots, keystrokes, clipboard contents, URLs, document names or window titles. App totals displayed in a chat are part of normal chat history. Use the panel to review them outside chat.

## Teach a specific workflow

App totals can suggest a favorite program. If you want JARVIS to repeat a particular sequence of clicks, use its existing **Teach Mode**. Type “Start teach mode”, demonstrate one non-sensitive workflow, then type “Stop teach mode”. Review the proposed steps before approving the skill. This is a separate, explicit recording session. Avoid entering private text during a demonstration.

## Run multiple tasks

Try “Open Calculator and Notepad, then search Google for how rainbows form and summarize three websites.” The local queue recognizes up to eight supported steps, including launching apps, checking system status, setting reminders and researching public topics. Use “then” between actions. Other tasks continue through the existing assistant and planner.

JARVIS checks the outcome of each step before continuing. **Stop** cancels further work. A step already sent to an app may have taken effect. A failed step, missing information or pending confirmation stops the sequence. After resolving the problem, request only the unfinished actions. Desktop actions never replay automatically after a restart.

Live voice can use this queue when a matching tool call arrives with a current transcript. Test coverage uses simulated speech transcripts. Local offline dictation retains its existing restriction on executing desktop actions. Use typed chat for local actions without internet.

## Research public pages

Try “Search how rainbows form in Google and get information from several websites.” This mode first requests Google results, then can try Bing, DuckDuckGo and Wikipedia references. Only use public search terms. The topic goes to search services, and participating sites receive normal web requests. The reader works in the background and leaves your signed-in browser alone. Local-only mode blocks online research.

JARVIS looks for relevant text from three different public HTTPS sites, shows short passages and links, and asks an installed local Ollama model for a summary when available. If it cannot support a generated summary, it shows the passages. Pages requiring a login, JavaScript or subscription can be inaccessible. Matching words and numbers cannot establish that a source or summary is correct. Check the original pages for important details. Select a chat citation and review the URL to open it in your browser.

If a connection fails, type **pending research** to see unfinished topics. Type **resume research** for a single topic or **resume research #2** to pick a specific one. The reader starts a fresh search for that topic. **Clear pending research** removes the queue. Completed topics leave the queue automatically. It retains up to twelve unfinished public queries for seven days, with pruning on access, in `Jarvis_Upgraded/memory/pending_research.sqlite3`. This is separate from chat history and action logs.

## Freefall

Freefall now runs as a desktop agent: see [Freefall mode](FREEFALL_WINDOWS.md). JARVIS's multi-step queue keeps using its copy of Freefall's MIT-licensed SQLite task store (`core/freefall_tasks.py`), so ordinary task sequencing needs no Freefall process.
