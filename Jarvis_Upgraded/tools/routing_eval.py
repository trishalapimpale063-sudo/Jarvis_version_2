"""Score specialist routing (core/prime/router.py) against labelled requests. No model, network or key is used.

usage:
  python tools/routing_eval.py                 score the tuning set and the held-out set
  python tools/routing_eval.py --misses dev    also list the tuning cases the router gets wrong
  python tools/routing_eval.py --sweep         try THRESHOLD/MARGIN values on the tuning set only
  python tools/routing_eval.py --outcomes      also run every case through consult() with the real specialists
                                               (offline, no model) and count what the user would receive

Labels: "none" (JARVIS answers or acts itself), "project", "clarify", a specialist id, or ids joined with "+"
in alphabetical order. A case passes when the route's label is one of its "expected" labels. Never tune on the
held-out set: it measures whether a change generalises (see tests/fixtures/routing/README.md)."""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EVALS = ROOT / "tests" / "fixtures" / "routing"
SPLITS = {"dev": EVALS / "routing_dev.json", "holdout": EVALS / "routing_holdout.json"}


def label(route) -> str:
    if route.category in ("project", "clarify"):
        return route.category
    return "+".join(sorted(route.agents)) if route.agents else "none"


def cases(split: str) -> list[dict]:
    return json.loads(SPLITS[split].read_text(encoding="utf-8"))["cases"]


def score(rows: list[dict]) -> dict:
    """Accuracy plus the two costly errors: a specialist for a request JARVIS should handle (slow, off-target),
    and no specialist where one was expected (a weaker answer)."""
    from core.prime.router import classify, closest
    closest.__globals__["_vectors"].cache_clear()
    out = {"cases": len(rows), "passed": 0, "false_specialist": 0, "missed_specialist": 0, "misses": []}
    for row in rows:
        got = label(classify(row["text"]))
        wanted = row["expected"]
        if got in wanted:
            out["passed"] += 1
            continue
        out["misses"].append((row["id"], row["text"], wanted, got))
        specialist = got not in ("none", "project", "clarify")
        if specialist and "none" in wanted:
            out["false_specialist"] += 1
        if got == "none" and any(w not in ("none", "project", "clarify") for w in wanted):
            out["missed_specialist"] += 1
    out["accuracy"] = round(out["passed"] / max(1, out["cases"]), 4)
    return out


@contextmanager
def settings(threshold: float, margin: float):
    from core.prime import router
    saved = router.THRESHOLD, router.MARGIN
    router.THRESHOLD, router.MARGIN = threshold, margin
    try:
        yield
    finally:
        router.THRESHOLD, router.MARGIN = saved


def outcomes(rows: list[dict]) -> dict:
    """What a chat request would get from core.prime.desktop.consult: a specialist answer, a quick local answer,
    the normal assistant (consult returned nothing), or a dead end (template text such as "Task blocked")."""
    import asyncio
    import tempfile
    import threading
    from core.prime import desktop
    from core.prime.registry import AGENTS, Registry
    from core.prime.runtime import Coordinator
    host = Coordinator(Registry(AGENTS, Path(tempfile.mkdtemp()) / "agents.json"))
    original, seen = host.run, []

    async def run(*args, **kwargs):
        seen.append(await original(*args, **kwargs))
        return seen[-1]
    host.run = run
    counts = {"specialist answer": 0, "quick answer": 0, "assistant": 0, "handed back": 0, "dead end": 0,
              "refusal or question shown": 0}
    detail = []
    for row in rows:
        seen.clear()
        reply = asyncio.run(desktop.consult(row["text"], threading.Event(), host=host))
        task = seen[-1] if seen else None
        if reply is None:
            kind = "handed back" if task is not None else "assistant"
        elif task is None:
            kind = "quick answer"
        elif desktop.answered(task):
            kind = "specialist answer"
        else:       # shown although not completed: a capability gap the owner chose, or a policy refusal/question
            kind = "dead end" if desktop.hand_back(task) else "refusal or question shown"
        counts[kind] += 1
        detail.append((row["id"], kind))
    return {"counts": counts, "detail": detail}


def line(name: str, s: dict) -> str:
    return (f"{name:8} {s['passed']:3}/{s['cases']:<3} {s['accuracy']:.1%}  false specialist {s['false_specialist']:2}  "
            f"missed specialist {s['missed_specialist']:2}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--misses", choices=list(SPLITS))
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--outcomes", action="store_true")
    parser.add_argument("--json", type=Path, help="write the scores and misses to this file")
    args = parser.parse_args(argv)
    from core.prime import router
    print(f"THRESHOLD={router.THRESHOLD} MARGIN={router.MARGIN}")
    results = {name: score(cases(name)) for name in SPLITS}
    for name, s in results.items():
        print(line(name, s))
    if args.misses:
        for case_id, text, wanted, got in results[args.misses]["misses"]:
            print(f"  {case_id}: {text[:70]!r} expected {'/'.join(wanted)} got {got}")
    if args.sweep:
        dev = cases("dev")
        grid = []
        for threshold in [x / 100 for x in range(25, 71, 2)]:
            for margin in [x / 100 for x in range(0, 25, 2)]:
                with settings(threshold, margin):
                    s = score(dev)
                grid.append((s["passed"], -s["false_specialist"], -abs(threshold - .47) - abs(margin - .12),
                             threshold, margin, s))
        grid.sort(reverse=True)
        print("best on the tuning set (ties go to the values closest to the current ones):")
        for passed, _, _, threshold, margin, s in grid[:8]:
            print(f"  THRESHOLD={threshold:.2f} MARGIN={margin:.2f}  " + line("dev", s))
    if args.outcomes:
        for name in SPLITS:
            results[name]["outcomes"] = outcomes(cases(name))
            print(f"{name:8} " + ", ".join(f"{k} {v}" for k, v in results[name]["outcomes"]["counts"].items()))
    if args.json:
        args.json.write_text(json.dumps({"threshold": router.THRESHOLD, "margin": router.MARGIN,
                                         "results": results}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
