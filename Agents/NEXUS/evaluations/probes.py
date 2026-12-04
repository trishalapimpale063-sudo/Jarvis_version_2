"""Unseen free-text probes, written after the heuristics were frozen and not tuned against.

There is no pass/fail: the output (mode, tools, summary, flagged items) is recorded in
evaluations/probe_results.json for human assessment in reports/EVALUATION_RESULTS.md.

    python -m evaluations.probes
"""

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nexus import execute_task  # noqa: E402
from nexus.registry import REGISTRY  # noqa: E402
from nexus.schemas import ExecutionContext  # noqa: E402

PROBES = [
    "We're moving all our servers to a new cloud vendor next month because their sales rep said it would halve our bill.",
    "Churn went up after the redesign, so we should roll back the redesign.",
    "Everyone on the team agrees we should hire two more engineers.",
    "Should I learn Rust or Go for backend jobs?",
    "The investors said our market is worth 50 billion dollars, so raising money will be easy.",
    "I think we need a bigger database server because queries are slow.",
    "Our competitor cut prices by 30%. Should we match them?",
    "Is it worth rewriting our Python backend in Go for performance?",
    "I'm considering quitting my job to work on my side project full time.",
    "Which is better for a small team: Jira, Trello or a spreadsheet?",
]


# Second set: written after the heuristics were frozen on 2026-11-30; recorded once, not tuned against.
FRESH = [
    "We plan to give every user free unlimited AI credits to grow faster.",
    "My manager says we must migrate to Kubernetes this quarter because all modern companies use it.",
    "Should we open-source our core library or keep it proprietary?",
    "Our NPS dropped from 45 to 30 since we introduced ads. Should we remove ads?",
    "I want to automate all customer support replies with an LLM.",
    "Three consultants recommended we expand to Europe, so we should do it next year.",
    "Is it a good idea to take a loan to buy a delivery van for my bakery?",
    "The app crashes every few days. I think we need to rewrite it from scratch.",
    "Should our team adopt a four-day work week?",
    "We can definitely finish the whole platform in two weeks if we work weekends.",
]


async def main() -> int:
    rows = []
    for q in PROBES + FRESH:
        req = {"protocol_version": "1.0", "task_id": "probe", "agent_id": "nexus", "query": q, "objective": q, "allowed_tools": sorted(REGISTRY)}
        d = (await execute_task(req, ExecutionContext(allowed_tools=frozenset(REGISTRY)))).to_dict()
        mode = next((v["detail"] for v in d["verification"] if v["check"] == "mode_selection"), "")
        rows.append({
            "set": "first (tuned against)" if q in PROBES else "fresh (not tuned)", "query": q, "status": d["status"], "mode": mode, "tools": d["usage"]["tools"], "summary": d["summary"],
            "flags": [f["text"][:200] for f in d["findings"] if f["text"].startswith(("[Hypothesis] Hidden", "[Reasoning issue]", "[Analysis] Options", "[Analysis] The request names"))],
            "next_steps": [s["objective"][:160] for s in d["suggested_next_steps"]][:4],
        })
    (ROOT / "evaluations" / "probe_results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf8")
    for r in rows:
        print(f"- {r['query'][:70]}\n    {r['status']} | {r['mode'][:70]} | tools={r['tools']}\n    summary: {r['summary'][:220]}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
