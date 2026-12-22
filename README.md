# JARVIS — Version 2 · The JARVIS Ecosystem

**A Windows AI desktop assistant plus a team of ten specialist agents it can call on.** JARVIS talks with you in real time, reads your screen, drives your apps and browser, and runs multi-step tasks. When a question needs an expert, it routes it to a specialist: finance, academics, engineering, research, security, data science, strategy, business, design or operations. That specialist does focused, read-only work and returns checked evidence.

![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Agents](https://img.shields.io/badge/specialist%20agents-10-8A2BE2)
![Protocol](https://img.shields.io/badge/JARVIS%20protocol-1.0-informational)
[![Agents: MIT](https://img.shields.io/badge/agents-MIT-yellow.svg)](Agents/NEXUS/LICENSE)
[![JARVIS: CC BY-NC 4.0](https://img.shields.io/badge/JARVIS-CC%20BY--NC%204.0-lightgrey.svg)](Jarvis_Upgraded/LICENSE)

> Version 1 (JARVIS on its own) is at [Jarvis_version_01](https://github.com/trishalapimpale063-sudo/Jarvis_version_01).
> Version 2 brings the assistant and all ten specialists together in one repository.

---

## What's inside

Say **Brief me** to see reminders, unfinished research and suggestions in **Your World**. See the [quick guide and Stonic reel review](STONIC_REVIEW.md).


Say “initialize my free fall” to open the [Freefall cursor](FREEFALL_WINDOWS.md) from the D drive. See [App memory and multi-step research](APP_MEMORY_AND_TASKS.md) for app memory and research.

```
Jarvis_Upgraded/      The JARVIS desktop assistant (voice, screen, apps, tasks, memory, integrations)
Agents/
  ALTAS/              ATLAS    · finance
  ATHENA/             ATHENA   · academics and STEM tutoring
  CHRONOS/            CHRONOS  · operations and scheduling
  FORGE/              FORGE    · software engineering
  MUSE/               MUSE     · creative and product design
  NEXUS/              NEXUS    · strategy and critical review
  ORACLE/             ORACLE   · research and fact-checking
  QUANTUM/            QUANTUM  · data science and machine learning
  SENTINEL/           SENTINEL · defensive security and privacy
  TITAN/              TITAN    · business and startups
```

Each folder has its own README with full details.

## JARVIS, the assistant

[`Jarvis_Upgraded/`](Jarvis_Upgraded) is the desktop app. Highlights:

- **Real-time voice** on the Gemini Live API, with a local "Hey Jarvis" wake word and push-to-talk.
- **Computer control.** It opens apps, finds files anywhere on the PC, and controls the browser through Playwright. It reads the screen with Windows OCR and UI Automation, and every action is checked afterwards.
- **A task engine and planner** for multi-step jobs, with retries, cancel and resume.
- **Memory** with no size cap. You can correct facts, and learned desktop skills come with self-healing.
- **Integrations:** Gmail, Outlook, Telegram, WhatsApp, Instagram, GitHub and MCP servers. Their secrets are encrypted with Windows DPAPI.
- **Several AI providers:** Gemini, OpenAI, DeepSeek and Anthropic, with optional OmniRoute.
- **Air Cursor**, which moves the mouse with your hand. **JARVIS Anywhere** lets you use it from your phone over Tailscale.
- **Safety.** Irreversible actions wait for a button **you** press, many actions can be undone, and a local audit log records changes.
- **Specialist routing (new in v2).** `core/prime/` matches a request to a specialist and runs it in an isolated worker process. The **Agent Command Center** in the Ultimate menu shows what each specialist is doing.

See [Jarvis_Upgraded/README.md](Jarvis_Upgraded/README.md) for setup and the full feature list.

## The specialist agents

All ten follow the same **JARVIS protocol 1.0**:

- an `agent.json` manifest listing their capabilities, tools, permissions and health check
- one `execute_task` entry point
- typed JSON requests and responses

They work offline first, are permission-scoped, and report evidence rather than guesses.

| Agent | Role | What it does |
|---|---|---|
| **ATLAS** | Financial analyst | Budgets and cash flow, statement reconciliation, unit economics, scenario projections, financial education |
| **ATHENA** | Academic tutor | Exact symbolic maths with worked steps, physics with unit checks, chemistry, algorithm traces, quizzes, textbook search |
| **CHRONOS** | Operations director | Breaks projects into steps, plans schedules and critical paths, writes progress reports and handoffs |
| **FORGE** | Software engineer | Code indexing, architecture graphs, debugging, dead-code and dependency audits, patches that need approval and can be rolled back |
| **MUSE** | Creative director | Creative briefs, website and app specs, design tokens, accessibility checks, offline 3D and motion previews |
| **NEXUS** | Strategic advisor | Decision matrices, sensitivity and regret analysis, decision trees, first-principles thinking, critical review of other agents' reports |
| **ORACLE** | Research scientist | Research plans, finding scholarly sources, claim-by-claim fact-checking, judging source credibility |
| **QUANTUM** | Data scientist | Loading data safely, data-quality checks, statistics and hypothesis tests, ML pipelines, model evaluation |
| **SENTINEL** | Security architect | Source and configuration review, dependency advisories, privacy assessment, security regression checks |
| **TITAN** | Business consultant | Idea validation, feasibility, market sizing (TAM/SAM/SOM), competitor matrices, customer segments, business models |

### Run an agent on its own

Each agent is a normal Python package. Most need **Python 3.13**; FORGE and ORACLE work on 3.11 or later.

```powershell
cd Agents\NEXUS
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
python -m nexus --help
```

Swap in any agent's folder and package name: `atlas`, `athena`, `chronos`, `forge`, `muse`, `nexus`, `oracle`, `quantum`, `sentinel` or `titan`. ATHENA, FORGE and ORACLE also include a `Run-<NAME>.ps1` launcher. Each agent has its own `.env.example` listing optional settings, such as a local or OpenAI-compatible model endpoint.

## Quick start (everything)

1. **Get the code**

   ```powershell
   git clone https://github.com/trishalapimpale063-sudo/Jarvis_version_2.git
   cd Jarvis_version_2
   ```

2. **Set up JARVIS:** see [Jarvis_Upgraded/README.md](Jarvis_Upgraded/README.md#quick-start). In short, run `python setup.py`, then `python main.py`, and enter your Gemini key on the first-launch screen.

3. **Set up the specialists you want.** Install each agent as shown above. JARVIS finds them in the `Agents/` folder next to it.

## Tests

Every project ships with its own test suite.

```powershell
# JARVIS: runs in a throwaway copy, so your keys and history are never touched
cd Jarvis_Upgraded
python tools\run_tests.py

# Any agent
cd Agents\QUANTUM
python -m pytest
```

## Privacy

Nothing personal is in this repository. API keys, the DPAPI vault, memory, chat history, logs, backups, virtual environments, build output and local agent state are all excluded by the `.gitignore` files. JARVIS and the agents create these on first run.

## Licence

- **`Jarvis_Upgraded/`** is a modified version of [MARK LIII](https://github.com/FatihMakes/Mark-LIII) by FatihMakes. It's licensed under [CC BY-NC 4.0](Jarvis_Upgraded/LICENSE): non-commercial use only, with credit.
- **`Agents/`**: the ten specialist agents are original work by the repository owner, released under the **[MIT License](Agents/NEXUS/LICENSE)**. Each agent folder has its own `LICENSE` file.
