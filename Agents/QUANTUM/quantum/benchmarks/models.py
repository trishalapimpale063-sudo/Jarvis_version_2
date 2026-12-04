"""Provider-independent AI model benchmarking through the injected gateway.

Execution (``run``) requires the host grants ``model_use`` and ``benchmark_execute``, a host-
declared price for every model (0 for local models), and an estimated worst-case cost
within ``ExecutionContext.spending_limit_usd``. Every call counts against the request's
``max_model_calls``. Actual responses, provider-reported model identifiers, latency and
token usage are recorded; costs are computed from provider-reported tokens x host-declared
prices and labelled as estimates, never as billed amounts.

Offline scoring (``score_recorded``) evaluates previously recorded responses with the same
deterministic scorers and statistics, without any model call.
"""

import asyncio
import time
from collections import defaultdict
from typing import Any

import numpy as np
from scipy import stats

from ..gateway import ModelRequest, request_model
from ..schemas import Status, TaskError
from ..stats.inference import wilson
from .scoring import score


def estimate_cost(suite: dict, models: list[str], pricing: dict) -> dict:
    per_model = {}
    for m in models:
        price = pricing.get(m)
        if price is None:
            per_model[m] = None
            continue
        tokens_in = sum(len(i.get("system", "")) // 3 + len(i["prompt"]) // 3 + 16 for i in suite["items"])
        tokens_out = sum(int(i.get("max_tokens", suite.get("settings", {}).get("max_tokens", 256))) for i in suite["items"])
        per_model[m] = {"worst_case_usd": tokens_in / 1e6 * float(price.get("input_per_mtok", 0)) + tokens_out / 1e6 * float(price.get("output_per_mtok", 0)),
                        "input_tokens_estimate": tokens_in, "max_output_tokens": tokens_out}
    return per_model


def preflight(suite: dict, models: list[str], ctx: Any, req: Any, usage: dict) -> dict:
    missing = [m for m in models if m not in ctx.pricing]
    if missing:
        raise TaskError("pricing_unknown", f"The host must declare a price (0 for local models) for {', '.join(missing)} before QUANTUM calls it; unpriced benchmarks are never run.", Status.BLOCKED)
    calls = len(suite["items"]) * len(models)
    left = req.max_model_calls - usage["model_calls"]
    if calls > left:
        raise TaskError("model_budget", f"The suite needs {calls} model calls ({len(suite['items'])} items x {len(models)} models) but the task allows {left}. Split the suite or raise max_model_calls (protocol maximum 100).", Status.BLOCKED)
    costs = estimate_cost(suite, models, ctx.pricing)
    worst = sum(c["worst_case_usd"] for c in costs.values() if c)
    if worst > ctx.spending_limit_usd + 1e-12:
        raise TaskError("spending_limit", f"Worst-case estimated cost ${worst:.4f} exceeds the host spending limit ${ctx.spending_limit_usd:.4f}. Nothing was sent.", Status.BLOCKED)
    return {"calls": calls, "worst_case_usd": worst, "per_model": costs}


async def run(suite: dict, models: list[str], gateway: Any, req: Any, ctx: Any, usage: dict, checkpoint: Any) -> list[dict]:
    """Execute every item against every model, sequentially (deterministic order, no hidden parallel spend)."""
    settings = suite.get("settings", {})
    records = []
    for item in suite["items"]:
        for model in models:
            checkpoint()
            messages = ([{"role": "system", "content": item["system"]}] if item.get("system") else []) + [{"role": "user", "content": item["prompt"]}]
            request = ModelRequest(messages, {}, int(item.get("max_tokens", settings.get("max_tokens", 256))), model, tuple(item.get("tools", ())))
            t0 = time.perf_counter()
            rec: dict[str, Any] = {"item_id": item["id"], "category": item["category"], "model_requested": model}
            try:
                reply = await request_model(gateway, request, req, ctx, usage)
                rec.update(response=reply.content[:4000], response_truncated=len(reply.content) > 4000, tool_calls=list(getattr(reply, "tool_calls", []) or [])[:5],
                           model_reported=getattr(reply, "model", None), input_tokens=reply.input_tokens, output_tokens=reply.output_tokens, error=None)
            except TaskError as exc:
                if exc.code == "model_budget":
                    raise
                rec.update(response="", tool_calls=[], model_reported=None, input_tokens=None, output_tokens=None, error=exc.code)
            except asyncio.CancelledError:
                raise
            rec["latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
            price = ctx.pricing.get(model, {})
            if rec.get("input_tokens") is not None and rec.get("output_tokens") is not None:
                rec["cost_usd_estimate"] = rec["input_tokens"] / 1e6 * float(price.get("input_per_mtok", 0)) + rec["output_tokens"] / 1e6 * float(price.get("output_per_mtok", 0))
            else:
                rec["cost_usd_estimate"] = None
            rec.update(score(item, rec["response"], rec["tool_calls"]) if rec["error"] is None else {"score": 0.0, "correct": False, "detail": f"call failed: {rec['error']}"})
            records.append(rec)
    return records


def score_recorded(suite: dict, responses: list[dict]) -> list[dict]:
    items = {i["id"]: i for i in suite["items"]}
    out = []
    for r in responses:
        item = items.get(r["item_id"])
        if item is None:
            raise TaskError("invalid_inputs", f"Recorded response refers to unknown item {r['item_id']}.")
        rec = {"item_id": item["id"], "category": item["category"], "model_requested": r["model"], "model_reported": r.get("model_reported"), "response": str(r.get("response", ""))[:4000],
               "tool_calls": r.get("tool_calls", []), "latency_ms": r.get("latency_ms"), "input_tokens": r.get("input_tokens"), "output_tokens": r.get("output_tokens"),
               "cost_usd_estimate": r.get("cost_usd"), "error": r.get("error")}
        rec.update(score(item, rec["response"], rec["tool_calls"]) if not rec["error"] else {"score": 0.0, "correct": False, "detail": f"recorded failure: {rec['error']}"})
        out.append(rec)
    return out


def aggregate(records: list[dict]) -> dict:
    by_model: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_model[r["model_requested"]].append(r)
    models = {}
    for m, rs in by_model.items():
        cats: dict[str, list[dict]] = defaultdict(list)
        for r in rs:
            cats[r["category"]].append(r)
        lat = [r["latency_ms"] for r in rs if r.get("latency_ms") is not None and not r.get("error")]
        tin = [r["input_tokens"] for r in rs if r.get("input_tokens") is not None]
        tout = [r["output_tokens"] for r in rs if r.get("output_tokens") is not None]
        cost = [r["cost_usd_estimate"] for r in rs if r.get("cost_usd_estimate") is not None]
        models[m] = {
            "items": len(rs),
            "model_reported": sorted({r["model_reported"] for r in rs if r.get("model_reported")}),
            "errors": sum(1 for r in rs if r.get("error")),
            "categories": {c: {"n": len(v), "correct": sum(r["correct"] for r in v), "accuracy": sum(r["correct"] for r in v) / len(v),
                               "accuracy_ci95": wilson(sum(r["correct"] for r in v), len(v)), "mean_score": float(np.mean([r["score"] for r in v]))} for c, v in sorted(cats.items())},
            "latency_ms": {"median": float(np.median(lat)), "p90": float(np.percentile(lat, 90)), "n": len(lat)} if lat else None,
            "tokens": {"input_total": int(sum(tin)), "output_total": int(sum(tout)), "reported_calls": min(len(tin), len(tout)), "unreported_calls": len(rs) - min(len(tin), len(tout))},
            "cost_usd_estimate_total": float(sum(cost)) if cost else None,
        }
    pairs = []
    names = sorted(by_model)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ca = {r["item_id"]: r["correct"] for r in by_model[a]}
            cb = {r["item_id"]: r["correct"] for r in by_model[b]}
            shared = sorted(set(ca) & set(cb))
            only_a = sum(1 for k in shared if ca[k] and not cb[k])
            only_b = sum(1 for k in shared if cb[k] and not ca[k])
            p = float(stats.binomtest(only_a, only_a + only_b, 0.5).pvalue) if only_a + only_b else 1.0
            pairs.append({"a": a, "b": b, "shared_items": len(shared), "a_only_correct": only_a, "b_only_correct": only_b, "mcnemar_exact_p": p,
                          "conclusion": ("difference unlikely to be chance (p < 0.05)" if p < 0.05 else "no reliable difference on these items")})
    return {"models": models, "paired_comparisons": pairs,
            "note": "Accuracies are measured on this suite only; Wilson 95% intervals show their uncertainty. They do not establish general model superiority."}
