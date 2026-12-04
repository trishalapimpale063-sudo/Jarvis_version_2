"""Controlled comparison of JARVIS configurations (e.g. A direct, B one specialist, C several,
D specialists + NEXUS review) on the same tasks.

QUANTUM does not run JARVIS or the specialists; the host executes each configuration and
supplies per-task outcomes. QUANTUM checks that the controlled variables really were held
constant, then measures accuracy, completion, unsupported-claim rate, failure rate, latency,
model calls and tokens, with paired tests against the reference configuration (exact
McNemar for correctness, Wilcoxon signed-rank for latency). More agents are never assumed
to be better: a configuration "measurably improves accuracy" only when the paired test
says so at the stated alpha.
"""

from collections import defaultdict
from typing import Any

import numpy as np
from scipy import stats

from ..schemas import TaskError
from ..stats.inference import wilson

CONTROLLED = ("model", "evidence", "tools", "token_budget", "dataset", "evaluation_criteria", "environment")


def analyze(configs: dict[str, dict], results: list[dict], reference: str = "A", alpha: float = 0.05) -> dict:
    if reference not in configs:
        raise TaskError("invalid_inputs", f"Reference configuration '{reference}' is not defined.")
    uncontrolled = []
    for var in CONTROLLED:
        vals = {k: str(v.get(var)) for k, v in configs.items() if v.get(var) is not None}
        if len(set(vals.values())) > 1:
            uncontrolled.append({"variable": var, "values": vals})
        if len(vals) < len(configs):
            missing = sorted(set(configs) - set(vals))
            if vals:
                uncontrolled.append({"variable": var, "values": vals, "undeclared_for": missing})
    by: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in results:
        if r["configuration"] not in configs:
            raise TaskError("invalid_inputs", f"Result for unknown configuration {r['configuration']}.")
        by[r["configuration"]][r["task_id"]] = r
    summary = {}
    for name, rows in by.items():
        vals = list(rows.values())
        correct = [float(v["correct"]) for v in vals if v.get("correct") is not None]
        k = int(sum(1 for c in correct if c >= 1.0))
        lat = [v["latency_ms"] for v in vals if v.get("latency_ms") is not None]
        claims = sum(v.get("claims", 0) for v in vals)
        unsupported = sum(v.get("unsupported_claims", 0) for v in vals)
        tokens = [v.get("input_tokens", 0) + v.get("output_tokens", 0) for v in vals]
        summary[name] = {
            "description": configs[name].get("description"),
            "tasks": len(vals),
            "accuracy": float(np.mean(correct)) if correct else None,
            "accuracy_ci95": wilson(k, len(correct)) if correct else None,
            "completion_rate": float(np.mean([bool(v.get("completed", True)) for v in vals])),
            "failure_rate": float(np.mean([bool(v.get("failed", False)) for v in vals])),
            "unsupported_claim_rate": unsupported / claims if claims else None,
            "latency_ms_median": float(np.median(lat)) if lat else None,
            "latency_ms_p90": float(np.percentile(lat, 90)) if lat else None,
            "model_calls_mean": float(np.mean([v.get("model_calls", 0) for v in vals])),
            "tokens_mean": float(np.mean(tokens)) if tokens else None,
            "usefulness_mean": float(np.mean([v["usefulness"] for v in vals if v.get("usefulness") is not None])) if any(v.get("usefulness") is not None for v in vals) else None,
        }
    if reference not in by:
        raise TaskError("invalid_inputs", f"No results for the reference configuration '{reference}'.")
    ref = by[reference]
    comparisons = {}
    direct_wins = defaultdict(list)
    for name, rows in by.items():
        if name == reference:
            continue
        shared = sorted(set(rows) & set(ref))
        if not shared:
            continue
        a = np.array([float(ref[t].get("correct", 0)) >= 1.0 for t in shared])
        b = np.array([float(rows[t].get("correct", 0)) >= 1.0 for t in shared])
        only_ref, only_new = int((a & ~b).sum()), int((b & ~a).sum())
        p = float(stats.binomtest(only_new, only_ref + only_new, 0.5).pvalue) if only_ref + only_new else 1.0
        la = np.array([ref[t].get("latency_ms", np.nan) for t in shared], dtype=float)
        lb = np.array([rows[t].get("latency_ms", np.nan) for t in shared], dtype=float)
        ok = np.isfinite(la) & np.isfinite(lb) & (la != lb)
        lat_p = float(stats.wilcoxon(lb[ok], la[ok]).pvalue) if ok.sum() >= 6 else None
        diff = float(b.mean() - a.mean())
        tok_ref = np.mean([ref[t].get("input_tokens", 0) + ref[t].get("output_tokens", 0) for t in shared])
        tok_new = np.mean([rows[t].get("input_tokens", 0) + rows[t].get("output_tokens", 0) for t in shared])
        if p < alpha and diff > 0:
            verdict = "measurably more accurate than the reference"
        elif p < alpha and diff < 0:
            verdict = "measurably LESS accurate than the reference"
        else:
            verdict = f"no measurable accuracy difference at alpha {alpha} with {len(shared)} shared tasks"
        comparisons[name] = {
            "shared_tasks": len(shared), "accuracy_difference": diff, "reference_only_correct": only_ref, "this_only_correct": only_new, "mcnemar_exact_p": p, "verdict": verdict,
            "latency_ratio_median": float(np.nanmedian(lb) / np.nanmedian(la)) if np.nanmedian(la) else None, "latency_wilcoxon_p": lat_p,
            "token_ratio": float(tok_new / tok_ref) if tok_ref else None,
            "accuracy_gain_per_1k_extra_tokens": float(diff / ((tok_new - tok_ref) / 1000)) if tok_new > tok_ref else None,
        }
        direct_wins[name] = [t for t in shared if a[shared.index(t)] and not b[shared.index(t)]]
    return {"reference": reference, "configurations": summary, "comparisons": comparisons, "uncontrolled_variables": uncontrolled,
            "tasks_where_reference_beats": {k: v[:20] for k, v in direct_wins.items() if v},
            "validity": "valid controlled comparison" if not uncontrolled else "CONFOUNDED: differences may be caused by the uncontrolled variables listed, not by the architecture"}
