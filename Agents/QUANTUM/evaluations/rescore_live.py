"""Re-score the stored live-run responses with the current deterministic scorers.

The raw model responses are kept unchanged in the run files; only scoring is recomputed. This makes
scorer corrections auditable: the summary shows the number as originally scored next to the
re-scored number. Writes evaluations/live_results_summary.json.

    python -m evaluations.rescore_live
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluations.llm_baseline import questions  # noqa: E402
from quantum.benchmarks.models import score_recorded  # noqa: E402
from quantum.benchmarks.scoring import score  # noqa: E402

EV = ROOT / "evaluations"
SUITE = json.loads((ROOT / "examples" / "benchmark_suite.json").read_text(encoding="utf8"))


def bench(name: str) -> dict:
    r = json.loads((EV / name).read_text(encoding="utf8"))
    calc = next((c for c in r["calculations"] if c["name"] == "benchmark_records"), None)
    if calc is None:
        return {"file": name, "status": r["status"], "errors": r["errors"], "note": "no responses recorded"}
    recs = calc["inputs"]["records"]
    new = score_recorded(SUITE, [{"item_id": x["item_id"], "model": x["model_requested"], "response": x["response"]} for x in recs])
    return {"file": name, "status": r["status"], "model_reported": sorted({x["model_reported"] for x in recs if x.get("model_reported")}),
            "as_scored": sum(x["correct"] for x in recs), "rescored": sum(x["correct"] for x in new), "n": len(recs),
            "items": {x["item_id"]: {"response": o["response"][:120], "as_scored": o["correct"], "rescored": x["correct"], "detail": x["detail"]} for x, o in zip(new, recs, strict=True)},
            "median_latency_ms": calc["inputs"]["aggregates"]["models"][recs[0]["model_requested"]]["latency_ms"]["median"]}


def comparison(name: str) -> dict:
    r = json.loads((EV / name).read_text(encoding="utf8"))
    items = {q["id"]: q for q in questions()}
    out = {"file": name, "plain_max_output_tokens": r.get("plain_max_output_tokens", 400), "models": {}}
    for model, m in r["models"].items():
        rows = m["rows"]
        out["models"][model] = {
            "plain_as_scored": sum(x["plain"]["correct"] for x in rows), "plain_rescored": sum(score(items[x["id"]], x["plain"]["answer_text"])["correct"] for x in rows),
            "quantum_as_scored": sum(x["quantum"]["correct"] for x in rows), "quantum_rescored": sum(score(items[x["id"]], x["quantum"]["answer_text"])["correct"] for x in rows),
            "n": len(rows), "plain_cut_off": sum(1 for x in rows if x["plain"].get("hit_token_limit") or x["plain"]["output_tokens"] >= r.get("plain_max_output_tokens", 400)),
            "plain_errors": [x["plain"]["error"] for x in rows if x["plain"].get("error")], "plain_input_tokens_max": max(x["plain"]["input_tokens"] for x in rows),
            "plain_median_latency_ms": m["summary"]["plain"]["median_latency_ms"], "quantum_median_latency_ms": m["summary"]["quantum"]["median_latency_ms"],
            "quantum_model_calls": m["summary"]["quantum"]["model_calls"], "plain_tokens": [m["summary"]["plain"]["input_tokens"], m["summary"]["plain"]["output_tokens"]],
        }
    return out


def main() -> int:
    summary = {"benchmarks": [bench(n) for n in ("live_benchmark_results_run1.json", "live_benchmark_results_run2.json", "live_benchmark_results_run3.json") if (EV / n).is_file()],
               "comparisons": [comparison(n) for n in ("llm_baseline_results_run1_400tok.json", "llm_baseline_results_run2_1500tok.json") if (EV / n).is_file()]}
    (EV / "live_results_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    for b in summary["benchmarks"]:
        print(b["file"], b["status"], f"{b.get('as_scored', '-')}/{b.get('n', '-')} -> {b.get('rescored', '-')}/{b.get('n', '-')}")
    for c in summary["comparisons"]:
        for m, v in c["models"].items():
            print(c["file"], m, f"plain {v['plain_as_scored']}->{v['plain_rescored']}/{v['n']} (cut off {v['plain_cut_off']}), quantum {v['quantum_as_scored']}->{v['quantum_rescored']}/{v['n']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
