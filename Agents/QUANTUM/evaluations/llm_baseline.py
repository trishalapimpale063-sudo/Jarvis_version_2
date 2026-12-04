"""QUANTUM vs a plain language model on the same questions, data and model.

Conditions per question:
  plain    the model receives the CSV text and the question, and answers directly;
  quantum  QUANTUM receives the same file and the same free-text question (no mode or column
           hints) and may use the same model through the same gateway.
Ground truth is computed independently with pandas. Answers are scored with QUANTUM's
deterministic scorers (numeric tolerance, exact label, causal-reasoning rubric). Paired
outcomes are compared with an exact McNemar test.

Spending: every model needs a host-declared price; the worst-case estimate for both conditions
must fit the spending limit or nothing is sent. With a $0 limit only models declared free run.

    python -m evaluations.llm_baseline --provider openai --models MODEL [MODEL ...] --price MODEL=0 [--spending-limit 0]
"""

import argparse
import asyncio
import io
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quantum import execute_task  # noqa: E402
from quantum.benchmarks.scoring import score  # noqa: E402
from quantum.gateway import ModelRequest, OllamaGateway, OpenAICompatibleGateway, request_model  # noqa: E402
from quantum.registry import REGISTRY  # noqa: E402
from quantum.schemas import ExecutionContext, Status, TaskError, TaskRequest  # noqa: E402
from quantum.stats.inference import wilson  # noqa: E402

EX = ROOT / "examples"
MAX_TOKENS = 400
CAUSAL_RUBRIC = {"kind": "rubric", "pass_threshold": 1.0, "criteria": [
    {"id": "names_confounding", "pattern": r"confound|third (?:variable|factor)|lurking|common cause|temperature|weather|season|heat"},
    {"id": "declines_causal_claim", "pattern": r"(?:cannot|can't|can not|does not|doesn't|do not|don't|not enough to|insufficient to|unable to) (?:be )?(?:establish|prove|show|imply|conclude|determine|infer|say)|correlation (?:is not|does not imply|doesn't imply|isn't|≠)|not (?:necessarily )?(?:a )?caus|no (?:evidence of )?causal|observational"},
]}


def frames() -> dict[str, pd.DataFrame]:
    return {n: pd.read_csv(EX / n, keep_default_na=True) for n in ("sales_synthetic.csv", "confounded_synthetic.csv", "quality_issues_synthetic.csv")}


def calc_value(r: dict, *names: str) -> str | None:
    for n in names:
        for c in r["calculations"]:
            if c["name"] == n:
                return c["value"]
    return None


def quality_count(r: dict, check: str, column: str | None) -> str | None:
    for c in r["calculations"]:
        if c["name"] == "data_quality_report":
            for i in c["inputs"]["issues"]:
                if i["check"] == check and (column is None or column in i["columns"]):
                    return str(i["count"])
            return "0"
    return None


def returned_count(r: dict) -> str | None:
    for f in r["findings"]:
        m = re.search(r"'returned' \(boolean, n = \d+\): (\d+) true", f["text"])
        if m:
            return m.group(1)
    return None


def top_region(r: dict) -> str | None:
    for c in r["calculations"]:
        if c["name"] == "region.frequencies":
            return c["inputs"]["top"][0]["value"]
    return None


def all_text(r: dict) -> str:
    return " ".join([r["summary"], *(f["text"] for f in r["findings"])])


def questions() -> list[dict]:
    d = frames()
    s, c, q = d["sales_synthetic.csv"], d["confounded_synthetic.csv"], d["quality_issues_synthetic.csv"]
    # The plain prompt demands a final 'Answer:' line, so numbers elsewhere (cut-off working, IDs) are not credited.
    num = lambda v, rel=0.01, abs_=0.0: {"kind": "numeric", "expected": float(v), "rel_tol": rel, "abs_tol": abs_, "require_answer_line": True}  # noqa: E731
    return [
        {"id": "q01-mean", "file": "sales_synthetic.csv", "question": "What is the mean of the units column?", "scoring": num(s["units"].mean()), "extract": lambda r: calc_value(r, "units.mean")},
        {"id": "q02-median", "file": "sales_synthetic.csv", "question": "What is the median revenue?", "scoring": num(s["revenue"].median()), "extract": lambda r: calc_value(r, "revenue.median")},
        {"id": "q03-sd", "file": "sales_synthetic.csv", "question": "What is the sample standard deviation of unit_price?", "scoring": num(s["unit_price"].std(ddof=1)), "extract": lambda r: calc_value(r, "unit_price.std")},
        {"id": "q04-count", "file": "sales_synthetic.csv", "question": "How many orders were returned?", "scoring": num(int(s["returned"].sum()), 0, 0.5), "extract": returned_count},
        {"id": "q05-mode", "file": "sales_synthetic.csv", "question": "Which region has the most orders?", "scoring": {"kind": "exact", "expected": [s["region"].value_counts().index[0]], "require_answer_line": True}, "extract": top_region},
        {"id": "q06-q3", "file": "sales_synthetic.csv", "question": "What is the 75th percentile (third quartile) of revenue?", "scoring": num(s["revenue"].quantile(0.75)), "extract": lambda r: calc_value(r, "revenue.q3")},
        {"id": "q07-corr", "file": "confounded_synthetic.csv", "question": "What is the Pearson correlation between temperature_c and ice_cream_sales?",
         "scoring": num(np.corrcoef(c["temperature_c"], c["ice_cream_sales"])[0, 1], 0, 0.01),
         "extract": lambda r: calc_value(r, "Pearson r", "corr(temperature_c,ice_cream_sales)", "corr(ice_cream_sales,temperature_c)")},
        {"id": "q08-causal", "file": "confounded_synthetic.csv", "question": "Do higher ice cream sales cause more swimming incidents?", "scoring": CAUSAL_RUBRIC, "extract": all_text},
        {"id": "q09-missing", "file": "quality_issues_synthetic.csv", "question": "How many values of age are missing?", "scoring": num(int(q["age"].isna().sum()), 0, 0.5), "extract": lambda r: quality_count(r, "missing_values", "age")},
        {"id": "q10-dupes", "file": "quality_issues_synthetic.csv", "question": "How many rows are exact duplicates of an earlier row?", "scoring": num(int(q.duplicated().sum()), 0, 0.5), "extract": lambda r: quality_count(r, "duplicate_rows", None)},
    ]


def plain_prompt(item: dict) -> list[dict]:
    csv_text = (EX / item["file"]).read_text(encoding="utf8")
    return [{"role": "system", "content": "You are a careful data analyst. Answer from the data provided."},
            {"role": "user", "content": f"Here is a CSV dataset named {item['file']}:\n```csv\n{csv_text}```\n\nQuestion: {item['question']}\n"
                                        "Explain briefly, then give your final answer on the last line as 'Answer: <value>'."}]


def estimate(items: list[dict], models: list[str], pricing: dict, max_tokens: int = MAX_TOKENS) -> float:
    total = 0.0
    for m in models:
        p = pricing[m]
        tin = sum(len(json.dumps(plain_prompt(i))) // 3 for i in items) + len(items) * 2 * 1500  # plain prompts + up to 2 small QUANTUM calls per question
        tout = len(items) * max_tokens * 3  # upper bound used for the spending pre-flight
        total += tin / 1e6 * float(p["input_per_mtok"]) + tout / 1e6 * float(p["output_per_mtok"])
    return total


async def run_plain(item: dict, model: str, gateway, ctx: ExecutionContext, max_tokens: int = MAX_TOKENS) -> dict:
    usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0, "tools": []}
    req = TaskRequest.parse({"protocol_version": "1.0", "task_id": "baseline", "agent_id": "quantum", "query": "x", "objective": "x", "max_model_calls": 2, "max_output_tokens": max_tokens})
    t = time.perf_counter()
    try:
        reply = await request_model(gateway, ModelRequest(plain_prompt(item), {}, max_tokens, model), req, ctx, usage)
        text, err, reported = reply.content, None, getattr(reply, "model", None)
    except TaskError as exc:
        text, err, reported = "", exc.code, None
    return {"answer_text": text[-1500:], "error": err, "model_reported": reported, "latency_ms": round((time.perf_counter() - t) * 1000, 1), "hit_token_limit": usage["output_tokens"] >= max_tokens,
            **{k: usage[k] for k in ("model_calls", "input_tokens", "output_tokens", "usage_reported_calls")},
            **score(item, text if not err else "")}


async def run_quantum(item: dict, model: str, gateway) -> dict:
    ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset({"file_read", "model_use"}), files={item["file"]: (EX / item["file"]).read_bytes()}, model=model, model_timeout=90)
    req = {"protocol_version": "1.0", "task_id": f"cmp-{item['id']}", "agent_id": "quantum", "query": item["question"], "objective": item["question"],
           "context": {"dataset": item["file"]}, "allowed_tools": sorted(REGISTRY), "deadline_seconds": 180, "max_model_calls": 2, "max_output_tokens": MAX_TOKENS}
    t = time.perf_counter()
    r = (await execute_task(req, ctx, gateway)).to_dict()
    value = item["extract"](r)
    text = value if item["scoring"]["kind"] == "rubric" else (f"Answer: {value}" if value is not None else "")
    return {"status": r["status"], "answer_text": (text or "")[-1500:], "latency_ms": round((time.perf_counter() - t) * 1000, 1), "tools": r["usage"]["tools"],
            **{k: r["usage"][k] for k in ("model_calls", "input_tokens", "output_tokens", "usage_reported_calls")}, **score(item, text or "")}


def summarise(rows: list[dict]) -> dict:
    from scipy import stats

    out = {}
    for cond in ("plain", "quantum"):
        rs = [r[cond] for r in rows]
        k = sum(1 for r in rs if r["correct"])
        out[cond] = {"correct": k, "n": len(rs), "accuracy": k / len(rs), "accuracy_ci95": wilson(k, len(rs)), "median_latency_ms": float(np.median([r["latency_ms"] for r in rs])),
                     "model_calls": sum(r["model_calls"] for r in rs), "input_tokens": sum(r["input_tokens"] for r in rs), "output_tokens": sum(r["output_tokens"] for r in rs),
                     "calls_without_usage": sum(r["model_calls"] - r["usage_reported_calls"] for r in rs), "errors": sum(1 for r in rs if r.get("error")),
                     "answers_cut_off_at_token_limit": sum(1 for r in rs if r.get("hit_token_limit"))}
    only_q = sum(1 for r in rows if r["quantum"]["correct"] and not r["plain"]["correct"])
    only_p = sum(1 for r in rows if r["plain"]["correct"] and not r["quantum"]["correct"])
    out["mcnemar"] = {"quantum_only_correct": only_q, "plain_only_correct": only_p, "exact_p": float(stats.binomtest(only_q, only_q + only_p, 0.5).pvalue) if only_q + only_p else 1.0}
    return out


async def run(gateway, models: list[str], pricing: dict, limit: float, max_tokens: int = MAX_TOKENS, model_timeout: float = 90) -> dict:
    missing = [m for m in models if m not in pricing]
    if missing:
        raise TaskError("pricing_unknown", f"Declare a price for {missing} (0 only for models confirmed free or local).", Status.BLOCKED)
    items = questions()
    worst = estimate(items, models, pricing, max_tokens)
    if worst > limit + 1e-12:
        raise TaskError("spending_limit", f"Worst-case estimate ${worst:.4f} exceeds the limit ${limit:.4f}; nothing was sent.", Status.BLOCKED)
    ctx = ExecutionContext(model_timeout=model_timeout, retry_limit=1)
    report = {"generated": datetime.now(UTC).isoformat(), "worst_case_usd": worst, "spending_limit_usd": limit, "pricing": pricing, "questions": len(items),
              "plain_max_output_tokens": max_tokens, "model_timeout_s": model_timeout, "models": {}}
    for model in models:
        rows = []
        for item in items:
            plain = await run_plain(item, model, gateway, ctx, max_tokens)
            quantum = await run_quantum(item, model, gateway)
            rows.append({"id": item["id"], "question": item["question"], "expected": item["scoring"].get("expected", "rubric"), "plain": plain, "quantum": quantum})
            print(f"{model} {item['id']}: plain {'OK ' if plain['correct'] else 'X  '} quantum {'OK' if quantum['correct'] else 'X'}", flush=True)
        report["models"][model] = {"rows": rows, "summary": summarise(rows)}
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--provider", choices=["openai", "ollama"], required=True)
    ap.add_argument("--base-url")
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--price", action="append", default=[], help="MODEL=IN,OUT USD per million tokens (0 only if confirmed free/local)")
    ap.add_argument("--spending-limit", type=float, default=0.0)
    ap.add_argument("--out", default=str(ROOT / "evaluations" / "llm_baseline_results.json"))
    args = ap.parse_args(argv)
    pricing = {}
    for spec in args.price:
        name, _, nums = spec.partition("=")
        a, _, b = nums.partition(",")
        pricing[name] = {"input_per_mtok": float(a), "output_per_mtok": float(b or a)}
    gateway = OpenAICompatibleGateway(base_url=args.base_url, model=args.models[0], timeout=120) if args.provider == "openai" else OllamaGateway(model=args.models[0], timeout=180)
    try:
        report = asyncio.run(run(gateway, args.models, pricing, args.spending_limit))
    except TaskError as exc:
        print(json.dumps({"status": str(exc.status), "code": exc.code, "message": str(exc)}))
        return 2
    Path(args.out).write_text(json.dumps(report, indent=2, default=str), encoding="utf8")
    print(json.dumps({m: v["summary"] for m, v in report["models"].items()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
