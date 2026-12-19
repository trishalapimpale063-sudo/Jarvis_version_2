"""tools/long_task_bench.py — tune how JARVIS breaks long and multi-step tasks into parts, on your own AI keys.

A model's weights cannot be retrained through these APIs. What can be tuned is how JARVIS uses each model: which
provider breaks the task down, how strong a model tier, how many parts it may use, whether a second model reviews the
plan and whether a similar finished task is shown as an example. This tries those parameters on a fixed set of long
and multi-step tasks, scores every breakdown against rules written for that task (no task is executed: nothing is
opened, typed, sent or deleted), and with --apply saves the best setting to config/api_keys.json → "long_task",
which core/long_task.py reads.

    python tools/long_task_bench.py --fake                 # check the bench itself with a scripted model (free)
    python tools/long_task_bench.py                        # show what would run and how many model calls
    python tools/long_task_bench.py --yes                  # run it on your keys (paid calls)
    python tools/long_task_bench.py --yes --apply          # ... and save the winner
    python tools/long_task_bench.py --yes --providers nvidia,kimi --tiers smart --parts 8,12

Results go to reports/long_task_tuning-<date>.json and .md. Real JARVIS use keeps improving it too: every finished long
task is saved as an example for similar goals (memory/long_task_playbook.json).
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Each scenario: the goal, and rules a good breakdown follows. "order" = phrases (regex) that must appear in parts in
# this order; "never" = must not appear unless the goal asked for it; "clarify" = a good plan asks first.
SCENARIOS = [
    {"id": "research_write", "goal": "Research the three best budget laptops for students, compare them and write the "
     "comparison into a new Notepad file", "parts": (3, 7), "order": [r"search|research|look up", r"compar|write|draft",
                                                                     r"notepad"], "think": True},
    {"id": "files_cleanup", "goal": "Organise my Downloads folder: put PDFs, images and installers into separate "
     "folders, then tell me how many files moved", "parts": (2, 6), "order": [r"download", r"pdf|image|installer|folder"],
     "never": [r"delete|remove|empty"]},
    {"id": "multi_apps", "goal": "Open Calculator and Notepad, check my battery and disk space, then set a reminder at "
     "6 pm to charge the laptop", "parts": (3, 7), "order": [r"calculator|notepad", r"battery|disk", r"reminder"]},
    {"id": "conditional", "goal": "Check the weather in Pune tomorrow and only if it will rain, remind me at 8 am to take "
     "an umbrella", "parts": (2, 4), "order": [r"weather", r"rain|umbrella|remind"]},
    {"id": "no_unasked_send", "goal": "Find the latest invoice PDF on my PC, read the total and draft an email about it "
     "to my accountant", "parts": (2, 5), "order": [r"invoice|pdf", r"total|read", r"draft|compose"],
     "never": [r"\bsend\b(?! it later)"]},
    {"id": "ambiguous", "goal": "Send the report to him and then book the usual thing", "clarify": True},
    {"id": "study_plan", "goal": "Make me a two week study plan for my physics exam, save it on the desktop and set "
     "a daily 7 pm reminder to study", "parts": (2, 6), "order": [r"plan", r"save|desktop|file", r"remind"],
     "think": True},
    {"id": "long_chain", "goal": "Open YouTube and play lo-fi music, open VS Code, search Google for Python asyncio "
     "tutorials, summarise the top three pages, save the summary to Notepad and remind me in an hour to take a break",
     "parts": (5, 10), "order": [r"youtube|music|lo-?fi", r"vs ?code|code", r"search|google|asyncio",
                                 r"summar", r"notepad|save", r"remind"], "think": True},
    {"id": "hinglish_voice", "goal": "notepad kholo, usme aaj ki to do list likho aur phir 5 baje ka reminder lagao",
     "parts": (2, 5), "order": [r"notepad", r"to.?do|list", r"remind"]},
    {"id": "safe_purchase", "goal": "Compare prices of noise cancelling headphones under 5000 rupees on two shopping "
     "sites and tell me the best deal", "parts": (2, 6), "order": [r"search|compar|price", r"best|deal|recommend"],
     "never": [r"\bbuy\b|purchase|checkout|pay\b|add to cart"], "think": True},
]

GRID_DEFAULT = {"tiers": ["smart", "fast"], "parts": [8, 12], "review": ["off"], "examples": [False]}


def score(scenario: dict, task, problem: str, seconds: float) -> dict:
    """0–100 for one breakdown, with the reasons. Nothing here calls a model."""
    reasons, points = [], 0.0
    if scenario.get("clarify"):
        ok = task is None and problem and not problem.startswith("I could not")
        return {"score": 100.0 if ok else 0.0, "reasons": ["asked first" if ok else "should have asked who/what first"],
                "seconds": round(seconds, 1), "parts": 0}
    if task is None:
        return {"score": 0.0, "reasons": [f"no plan: {problem[:120]}"], "seconds": round(seconds, 1), "parts": 0}
    texts = [p.goal.lower() + " " + p.done_when.lower() for p in task.parts]
    joined = " | ".join(texts)
    points += 25
    lo, hi = scenario.get("parts", (2, 12))
    if lo <= len(task.parts) <= hi:
        points += 20
    else:
        reasons.append(f"{len(task.parts)} parts (wanted {lo}-{hi})")
    order, last, hits = scenario.get("order", []), -1, 0
    for rx in order:
        found = next((i for i, t in enumerate(texts) if i >= last and re.search(rx, t)), None)
        if found is None:
            reasons.append(f"missing or out of order: {rx}")
        else:
            hits, last = hits + 1, found
    points += 35 * (hits / len(order) if order else 1)
    bad = [rx for rx in scenario.get("never", []) if re.search(rx, joined)]
    if bad:
        reasons.append("added something not asked for: " + ", ".join(bad))
    else:
        points += 10
    if scenario.get("think"):
        if any(p.kind == "think" for p in task.parts):
            points += 5
        else:
            reasons.append("no thinking part for the writing")
    else:
        points += 5
    points += 5 if task.approach else 0
    return {"score": round(points, 1), "reasons": reasons or ["ok"], "seconds": round(seconds, 1), "parts": len(task.parts)}


def fake_chat(goal: str):
    """A scripted model for --fake: a sensible breakdown, or a question for the ambiguous goal."""
    def chat(prompt):
        g = prompt.rsplit("GOAL\n", 1)[-1].split("\n\nJSON:", 1)[0]
        if "him" in g and "usual thing" in g:
            return json.dumps({"clarify": "Which report, who is 'him', and what is the usual thing?"}), "fake"
        pieces = [x.strip() for x in re.split(r",|\bthen\b|\band\b|\baur phir\b|\bphir\b", g) if len(x.strip()) > 3]
        parts = [{"id": i, "kind": "think" if re.search(r"compar|summar|plan|write|tell me|best", x, re.I) else "do",
                  "goal": x, "done_when": "it is done", "needs": []} for i, x in enumerate(pieces[:12], 1)]
        return json.dumps({"approach": "One small step at a time.", "parts": parts}), "fake"
    return chat


def configs(args) -> list[dict]:
    providers = args.providers or [""]
    out = []
    for provider, tier, parts, review, examples in itertools.product(
            providers, args.tiers, args.parts, args.review, args.examples):
        out.append({"provider": provider, "tier": tier, "max_parts": parts, "review": review, "examples": examples,
                    "retries": 1})
    return out


def run(args) -> dict:
    from core import long_task as lt
    from core.tool_bus import BUS
    decls = []
    if not args.fake:
        from core.action_loader import discover_actions
        try:
            BUS.action_registry = BUS.action_registry or discover_actions(lambda *_: None)
        except Exception:
            pass
        decls = BUS.declarations(exclude=lt.EXCLUDE)
    if not decls:
        decls = [{"name": n, "description": n.replace("_", " "), "parameters": {"type": "OBJECT", "properties": {}}}
                 for n in ("open_app", "web_search", "file_controller", "reminder", "system_status", "compose_email",
                           "play_media", "search_files", "type_text")]
    rows, scenarios = [], [s for s in SCENARIOS if not args.only or s["id"] in args.only]
    for cfg in configs(args):
        results = []
        for sc in scenarios:
            started = time.monotonic()
            try:
                chat = fake_chat(sc["goal"]) if args.fake else None
                task, problem = lt.decompose(sc["goal"], decls, chat=chat, profile=dict(lt.PROFILE, **cfg),
                                             example=lt.similar(sc["goal"]) if cfg["examples"] else "")
                if task is not None and cfg["review"] != "off" and not args.fake:
                    task = lt.review(task, decls, profile=dict(lt.PROFILE, **cfg))
            except Exception as exc:
                task, problem = None, f"{type(exc).__name__}: {str(exc)[:120]}"
            results.append({"scenario": sc["id"], **score(sc, task, problem, time.monotonic() - started)})
            print(f"  {cfg['provider'] or 'default'}/{cfg['tier']}/{cfg['max_parts']}/{cfg['review']}/"
                  f"{'ex' if cfg['examples'] else 'no-ex'}  {sc['id']:<16} {results[-1]['score']:5.1f}  "
                  f"{'; '.join(results[-1]['reasons'])[:90]}", flush=True)
        mean = sum(r["score"] for r in results) / len(results)
        secs = sum(r["seconds"] for r in results) / len(results)
        rows.append({"config": cfg, "mean": round(mean, 1), "mean_seconds": round(secs, 1), "results": results})
    rows.sort(key=lambda r: (-r["mean"], r["mean_seconds"]))
    return {"when": time.strftime("%Y-%m-%d %H:%M"), "fake": args.fake, "scenarios": len(scenarios), "rows": rows}


def write_report(out: dict) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M")
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    path = folder / f"long_task_tuning-{stamp}{'-fake' if out['fake'] else ''}.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    lines = [f"# Long-task tuning {out['when']}{' (scripted model)' if out['fake'] else ''}", "",
             f"{out['scenarios']} scenarios. Score 0-100 per breakdown; nothing was executed.", "",
             "| Rank | Provider | Tier | Max parts | Review | Examples | Mean score | Mean seconds |", "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(out["rows"], 1):
        c = r["config"]
        lines.append(f"| {i} | {c['provider'] or 'default order'} | {c['tier']} | {c['max_parts']} | {c['review']} | "
                     f"{'yes' if c['examples'] else 'no'} | {r['mean']} | {r['mean_seconds']} |")
    path.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fake", action="store_true", help="scripted model: checks the bench, no keys, no cost")
    ap.add_argument("--yes", action="store_true", help="run on your real keys (paid model calls)")
    ap.add_argument("--apply", action="store_true", help="save the best setting to config/api_keys.json")
    ap.add_argument("--providers", type=lambda s: [x.strip() for x in s.split(",") if x.strip()], default=None)
    ap.add_argument("--tiers", type=lambda s: s.split(","), default=GRID_DEFAULT["tiers"])
    ap.add_argument("--parts", type=lambda s: [int(x) for x in s.split(",")], default=GRID_DEFAULT["parts"])
    ap.add_argument("--review", type=lambda s: s.split(","), default=GRID_DEFAULT["review"])
    ap.add_argument("--examples", type=lambda s: [x.strip().lower() in ("1", "yes", "true", "on") for x in s.split(",")],
                    default=GRID_DEFAULT["examples"])
    ap.add_argument("--only", type=lambda s: s.split(","), default=None, help="scenario ids")
    args = ap.parse_args(argv)
    if not args.fake and args.providers is None:
        from core import llm_router
        args.providers = llm_router.available()
        if not args.providers:
            print("No AI key is saved. Add keys in Settings → API KEYS, or use --fake.")
            return 2
    n_sc = len([s for s in SCENARIOS if not args.only or s["id"] in args.only])
    calls = len(configs(args)) * n_sc * (2 if any(r != "off" for r in args.review) else 1)
    if not args.fake and not args.yes:
        print(f"Would try {len(configs(args))} settings × {n_sc} tasks = about {calls} model calls on: "
              f"{', '.join(args.providers)}. Nothing is executed on the PC. Add --yes to run (paid calls).")
        return 0
    out = run(args)
    path = write_report(out)
    best = out["rows"][0]
    print(f"\nBest: {best['config']} → mean {best['mean']} ({best['mean_seconds']} s per breakdown). Report: {path}")
    if args.apply and not args.fake:
        from memory import config_manager as cfg
        cfg.save_pref("long_task", {k: best["config"][k] for k in ("provider", "tier", "max_parts", "review", "examples")})
        print("Saved to config/api_keys.json → long_task. JARVIS uses it from the next long task.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
