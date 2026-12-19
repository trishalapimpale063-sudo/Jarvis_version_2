# Freefall mode, LLM Council, long tasks, silent mode and new AI keys

Added 17 December 2026. Restart JARVIS once to load them. Every command works by voice and by typing in chat.

## "Hey Jarvis, initialize my free fall"

Freefall mode: the real Freefall agent does what you ask on the whole desktop, one task after another, while JARVIS keeps listening. “Stop free fall” ends it and Esc twice stops a task. Full guide: [Freefall mode](FREEFALL_WINDOWS.md). (The one-window Freefall panel and Skydive were removed on 17 Dec 2026.)

## LLM Council

Put a tag before the prompt, or say “Make LLM council”:

```
#council What is the best laptop for programming under 80,000 rupees?
Make LLM council: should I learn Rust or Go first?
LLM council: is intermittent fasting healthy?
/council   @council   [council]   /llm-council   #quick-council
```

1. **Answer.** Every model you have a key for answers on its own: OpenAI, Gemini, DeepSeek, Claude, Nemotron 3 Ultra and Kimi K3.1 Pro.
2. **Debate.** Each model reads the others' anonymous answers, names their mistakes, concedes where another answer is better, and rewrites its own.
3. **Rank.** Each model ranks the improved answers without knowing who wrote them.
4. **Chair.** The best-placed model writes the final answer from all of this and lists where the models still disagree.

The reply shows a table with each model's average rank, whether it changed its answer during the debate, and which single answer was best. A full council with six models makes at least 19 calls and takes two to five minutes. Use `#quick-council` to skip the debate and ranking. **Ultimate → LLM Council** shows the same thing with checkboxes; tick **Show each member's own answer** to read every answer, critique and review.

## Long tasks

```
long task: research the three best budget laptops, compare them and write the comparison in Notepad
#longtask organise my Downloads folder by file type and tell me how many files moved
Break this into small steps and do them one by one: clean my desktop and back up my photos to D:\Backup
```

1. **Break it down.** A strong model splits the goal into 2–12 small parts. Each part either acts on the PC or thinks, and has a "done when" check. If a goal is too vague (“send it to him”), JARVIS asks you first instead of guessing.
2. **Find the best way.** If you have a key for a second provider, that model checks the plan for missing, misordered, risky or unrequested parts and can return a better one.
3. **Do it.** Each part is planned against JARVIS's real tools and run by the task engine. The engine still asks before anything that sends, pays or can't be undone. A failed part is re-planned once with the failure in view; a second failure stops the task and keeps its progress.
4. **Remember it.** “Long task status” shows the progress. “Resume long task” continues from the part that stopped, and “Cancel long task” ends it. A finished task's plan (never its results) is saved as an example for similar goals.

By voice, the work runs in the background. Progress goes to the activity log and the report to the chat, and JARVIS says when it's done.

### Tuning on your keys

The cloud models can't be retrained from JARVIS. What can be tuned is how JARVIS uses them, and `tools/long_task_bench.py` does that. It scores how each provider and setting breaks down 10 long and multi-step tasks, and checks the order, the right number of parts, nothing unrequested (sending, buying, deleting) and asking first when the goal is vague. Nothing is executed.

```powershell
Set-Location D:\JARVIS_ECOSYSTEM\Jarvis_Upgraded
python tools\long_task_bench.py                 # shows the cost first; makes no calls
python tools\long_task_bench.py --yes --apply   # runs it (paid calls) and saves the best setting
```

## Silent mode

Say **“Please be silent and work as I say”**. Other phrases that work: “be quiet”, “silent mode”, “stop talking and just do it”, “chup raho”. JARVIS keeps listening and carrying out every request, but plays no voice. Replies appear as text in the chat and log, and Freefall sessions start with **Speak** off.

Say **“You can talk again”** or **“silent mode off”** to hear it again. Silent mode lasts until you turn it off or restart JARVIS. A bare “stop talking” does not turn it on; it needs “… and just do it” or one of the phrases above.

## NVIDIA Nemotron 3 Ultra and Kimi K3.1 Pro

Add the keys in **Settings → API Key & Setup**. The key list now scrolls.

| Field | Key | Model used |
|---|---|---|
| NVIDIA API KEY | `nvapi-…` from build.nvidia.com | `nvidia/nemotron-3-ultra-550b-a55b` |
| KIMI API KEY | a Moonshot key (platform.moonshot.ai), or the same `nvapi-…` key | `moonshotai/kimi-k3.1-pro` on NVIDIA, or `kimi-k3.1-pro` on Moonshot |

JARVIS checks each key with one tiny request after you save it, and **Settings → Integrations → AI Providers → Test** checks it again. Both models join the LLM Council and can plan long tasks. Normal chat uses them last unless you put them first in your brain order. They are text-only here, so screen and image questions skip them.

To pin another model or address, add this to `config/api_keys.json`:

```json
"provider_models": {"nvidia": "nvidia/nemotron-3-ultra-550b-a55b", "kimi": "kimi-k3.1-pro"},
"provider_base_urls": {"kimi": "https://api.moonshot.cn/v1"}
```

The model names were checked against NVIDIA's public model list on 17 Dec 2026. Neither provider has been called with a real key yet, because no NVIDIA or Kimi key is saved.
