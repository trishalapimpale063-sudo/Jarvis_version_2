"""Evidence-based model-routing recommendations from measured benchmark aggregates.

Rule per task category: among models whose measured accuracy is within ``tolerance`` of the
best and whose lower 95% bound is at least ``min_accuracy``, prefer the lowest estimated
cost, then the lowest median latency. Categories with fewer than ``min_items`` items per
model are marked insufficient evidence. Categories the host marks as exact calculation go to
a deterministic tool when one is available. Output is a proposal requiring approval; the
current configuration is echoed back as the rollback reference. Nothing is changed.
"""

from typing import Any


def recommend(aggregates: dict, current: dict | None = None, tolerance: float = 0.05, min_accuracy: float = 0.0, min_items: int = 20, deterministic: dict | None = None) -> dict:
    models = aggregates["models"]
    cats = sorted({c for m in models.values() for c in m["categories"]})
    out: dict[str, Any] = {"recommendations": {}, "rule": f"within {tolerance:.0%} of best accuracy and lower 95% bound >= {min_accuracy:.0%}; then cheapest; then fastest",
                           "status": "PROPOSAL — requires approval; JARVIS routing was not modified", "rollback_reference": current or "current configuration not supplied"}
    for cat in cats:
        if deterministic and cat in deterministic:
            out["recommendations"][cat] = {"route_to": f"deterministic tool: {deterministic[cat]}", "reason": "exact calculation category: a deterministic tool gives exact, reproducible results without model cost"}
            continue
        rows = []
        for name, m in models.items():
            c = m["categories"].get(cat)
            if not c:
                continue
            per_item_cost = (m["cost_usd_estimate_total"] / m["items"]) if m.get("cost_usd_estimate_total") is not None and m["items"] else None
            rows.append({"model": name, "accuracy": c["accuracy"], "ci_low": (c["accuracy_ci95"] or [0, 0])[0], "n": c["n"],
                         "cost_per_item": per_item_cost, "latency_ms": (m.get("latency_ms") or {}).get("median"), "error_rate": m["errors"] / m["items"] if m["items"] else None})
        if not rows:
            continue
        best = max(r["accuracy"] for r in rows)
        eligible = [r for r in rows if r["accuracy"] >= best - tolerance and r["ci_low"] >= min_accuracy]
        insufficient = any(r["n"] < min_items for r in rows)
        if not eligible:
            out["recommendations"][cat] = {"route_to": None, "reason": f"no model reaches a lower 95% bound of {min_accuracy:.0%}", "candidates": rows}
            continue
        eligible.sort(key=lambda r: (r["cost_per_item"] if r["cost_per_item"] is not None else float("inf"), r["latency_ms"] if r["latency_ms"] is not None else float("inf"), -r["accuracy"]))
        pick = eligible[0]
        out["recommendations"][cat] = {
            "route_to": pick["model"],
            "evidence": f"accuracy {pick['accuracy']:.1%} (95% lower bound {pick['ci_low']:.1%}, n = {pick['n']}) vs best {best:.1%}",
            "cost_per_item_usd_estimate": pick["cost_per_item"], "latency_ms_median": pick["latency_ms"],
            "confidence": "insufficient evidence (fewer than " + str(min_items) + " items per model) — treat as provisional" if insufficient else "adequate sample for a provisional default",
            "candidates": rows,
        }
    return out
