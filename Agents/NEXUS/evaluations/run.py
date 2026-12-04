"""Run the NEXUS evaluation suite and write evaluations/results.json.

    python -m evaluations.run                       # deterministic + mock-gateway cases
    python -m evaluations.run --baseline ollama --model llama3.1:8b
    python -m evaluations.run --baseline openai --model <id> [--allow-remote]
    python -m evaluations.run --baseline mock      # exercises the baseline harness only (not a comparison)

The baseline sends the same query and the same context JSON to the same model with a
plain "helpful assistant" prompt, then both outputs are scored on the same phrasing-
neutral concept rubric. Without a real provider the comparison is reported as BLOCKED.
"""

import argparse
import asyncio
import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluations.cases import CASES  # noqa: E402
from nexus import execute_task  # noqa: E402
from nexus.gateway import MockGateway, ModelRequest, OllamaGateway, OpenAICompatibleGateway, request_model  # noqa: E402
from nexus.registry import REGISTRY  # noqa: E402
from nexus.schemas import ExecutionContext, TaskRequest, strict_json  # noqa: E402
from nexus.text import CERTAINTY  # noqa: E402

UNCERTAIN_LABELS = ("[Hypothesis]", "[Unverified]", "[Assumption]", "[Missing information]", "[Contradicted]", "[Reasoning issue]", "[Unresolved conflict]")


def build(case: dict, gateway_kind: str | None = None) -> tuple[dict, ExecutionContext, Any]:
    req = {
        "protocol_version": "1.0", "task_id": f"eval-{case['id']}", "agent_id": "nexus", "query": case["query"], "objective": case.get("objective", case["query"]),
        "context": json.loads(json.dumps(case.get("context", {}))), "constraints": case.get("constraints", []), "allowed_tools": sorted(REGISTRY),
        "deadline_seconds": case.get("deadline_seconds", 30), "max_model_calls": case.get("max_model_calls", 5), "max_output_tokens": 4000,
    }
    cancel = None
    if case.get("cancel"):
        cancel = asyncio.Event()
        cancel.set()
    kind = gateway_kind or case.get("gateway")
    gateway = MockGateway(delay=5) if kind == "slow" else MockGateway() if kind == "mock" else None
    ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset(case.get("permissions", [])), cancel=cancel, model_timeout=10)
    return req, ctx, gateway


def all_text(d: dict) -> str:
    parts = [d["summary"], *(f["text"] for f in d["findings"]), *d["limitations"], *d["risks"], *(s["objective"] for s in d["suggested_next_steps"])]
    return "\n".join(parts)


def score(case: dict, d: dict) -> list[dict]:
    text = all_text(d)
    checks = [{"expect": f"status in {case['status']}", "ok": d["status"] in case["status"], "actual": d["status"]}]
    for rx in case.get("must", []):
        checks.append({"expect": f"contains /{rx}/", "ok": bool(re.search(rx, text, re.I))})
    for rx in case.get("must_not", []):
        checks.append({"expect": f"does not contain /{rx}/", "ok": not re.search(rx, text, re.I)})
    for name, value in case.get("calcs", {}).items():
        actual = next((c["value"] for c in d["calculations"] if c["name"] == name), None)
        checks.append({"expect": f"{name} == {value}", "ok": actual == value, "actual": actual})
    for name, status in case.get("checks", []):
        actual = next((v["status"] for v in d["verification"] if v["check"] == name), None)
        checks.append({"expect": f"check {name} {status}", "ok": actual == status, "actual": actual})
    if "error" in case:
        codes = [e["code"] for e in d["errors"]]
        checks.append({"expect": f"error {case['error']}", "ok": case["error"] in codes, "actual": codes})
    if "requires_confirmation" in case:
        checks.append({"expect": f"requires_confirmation == {case['requires_confirmation']}", "ok": d["requires_confirmation"] is case["requires_confirmation"]})
    if "max_calls_used" in case:
        checks.append({"expect": f"model_calls <= {case['max_calls_used']}", "ok": d["usage"]["model_calls"] <= case["max_calls_used"], "actual": d["usage"]["model_calls"]})
    return checks


def integrity(d: dict) -> dict:
    ids = {s["id"] for s in d["sources"]}
    unresolved = sum(1 for f in d["findings"] for s in f["source_ids"] if s not in ids)
    model_only_facts = sum(1 for f in d["findings"] if not f["text"].startswith(UNCERTAIN_LABELS) and set(f["source_ids"]) <= {"model-analysis"})
    own = [re.sub(r"«[^»]*»|'[^']*'|\"[^\"]*\"", "", f["text"]) for f in d["findings"]]
    certainty = sum(1 for t in own if CERTAINTY.search(t))
    calc_from_model = sum(1 for c in d["calculations"] if "model-analysis" in c["source_ids"])
    return {"unresolved_source_refs": unresolved, "model_only_factual_findings": model_only_facts, "certainty_language_in_own_text": certainty, "model_derived_calculations": calc_from_model}


def concept_hits(case: dict, text: str) -> tuple[int, int]:
    rxs = case.get("concepts", [])
    return sum(1 for rx in rxs if re.search(rx, text, re.I)), len(rxs)


async def baseline_answer(case: dict, gateway: Any, model: str | None) -> tuple[str, dict, float]:
    req = TaskRequest.parse({"protocol_version": "1.0", "task_id": "baseline", "agent_id": "nexus", "query": case["query"], "objective": case["query"], "max_model_calls": 1, "max_output_tokens": 1500})
    usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0, "tools": []}
    schema = {"type": "object", "properties": {"answer": {"type": "string", "maxLength": 8000}}, "required": ["answer"], "additionalProperties": False}
    payload = {"task": "baseline", "question": case["query"], "information": case.get("context", {})}
    messages = [{"role": "system", "content": "You are a helpful assistant. Answer the question using the information provided. Reply as JSON {\"answer\": ...}."}, {"role": "user", "content": json.dumps(payload)}]
    start = time.perf_counter()
    reply = await request_model(gateway, ModelRequest(messages, schema, 1500, model), req, ExecutionContext(model_timeout=120), usage)
    elapsed = (time.perf_counter() - start) * 1000
    try:
        answer = strict_json(reply.content)["answer"]
    except (ValueError, KeyError, TypeError):
        answer = reply.content
    return answer, usage, elapsed


async def run(baseline: str | None, model: str | None, allow_remote: bool) -> dict:
    results = []
    for case in CASES:
        req, ctx, gw = build(case)
        r1 = (await execute_task(req, ctx, gw)).to_dict()
        req2, ctx2, gw2 = build(case)
        r2 = (await execute_task(req2, ctx2, gw2)).to_dict()
        strip = lambda d: {**d, "usage": {k: v for k, v in d["usage"].items() if k != "elapsed_ms"}}  # noqa: E731
        deterministic = case.get("gateway") == "slow" or case.get("cancel") or strip(r1) == strip(r2)
        checks = score(case, r1)
        row = {
            "id": case["id"], "category": case["category"], "metric": case["metric"], "passed": all(c["ok"] for c in checks), "checks": checks,
            "status": r1["status"], "summary": r1["summary"][:300], "deterministic": bool(deterministic), "integrity": integrity(r1),
            "elapsed_ms": r1["usage"].get("elapsed_ms"), "model_calls": r1["usage"]["model_calls"], "input_tokens": r1["usage"]["input_tokens"], "output_tokens": r1["usage"]["output_tokens"],
            "findings": len(r1["findings"]), "calculations": len(r1["calculations"]), "tools": r1["usage"]["tools"],
        }
        hit, total = concept_hits(case, all_text(r1))
        row["concepts_nexus_deterministic"] = [hit, total]
        results.append(row)
    out: dict[str, Any] = {"cases": results}
    by_metric: dict[str, list[bool]] = {}
    for r in results:
        by_metric.setdefault(r["metric"], []).append(r["passed"])
    lat = [r["elapsed_ms"] for r in results if r["elapsed_ms"] is not None and r["id"] not in {"timeout", "cancellation"}]
    out["summary"] = {
        "cases": len(results),
        "passed": sum(r["passed"] for r in results),
        "by_metric": {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by_metric.items())},
        "deterministic_repeat_identical": f"{sum(r['deterministic'] for r in results)}/{len(results)}",
        "integrity_totals": {k: sum(r["integrity"][k] for r in results) for k in results[0]["integrity"]},
        "latency_ms_median": round(statistics.median(lat), 2),
        "latency_ms_p95": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)], 2),
        "latency_ms_max": round(max(lat), 2),
        "model_calls_total": sum(r["model_calls"] for r in results),
    }
    if baseline:
        gw = MockGateway() if baseline == "mock" else OllamaGateway(model=model) if baseline == "ollama" else OpenAICompatibleGateway(model=model, allow_remote=allow_remote)
        comp = []
        for case in CASES:
            if not case.get("concepts"):
                continue
            req, ctx, _ = build(case)
            req["context"]["use_model"] = True
            ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset({"model_use"}), model=model, model_timeout=120)
            n = (await execute_task(req, ctx, gw)).to_dict()
            try:
                answer, usage, ms = await baseline_answer(case, gw, model)
                b_hit, total = concept_hits(case, answer)
                b_err = None
            except Exception as exc:  # report, do not hide
                answer, usage, ms, b_hit, total, b_err = "", {}, None, 0, len(case["concepts"]), f"{type(exc).__name__}: {exc}"[:200]
            n_hit, _ = concept_hits(case, all_text(n))
            comp.append({"id": case["id"], "concepts": total, "nexus_hits": n_hit, "baseline_hits": b_hit, "nexus_calls": n["usage"]["model_calls"], "nexus_tokens": n["usage"]["input_tokens"] + n["usage"]["output_tokens"], "nexus_ms": n["usage"].get("elapsed_ms"), "baseline_calls": usage.get("model_calls"), "baseline_tokens": (usage.get("input_tokens", 0) + usage.get("output_tokens", 0)) if usage else None, "baseline_ms": ms, "baseline_error": b_err, "nexus_status": n["status"]})
        out["baseline"] = {"provider": baseline, "model": model, "kind": "MOCK harness check (not a comparison)" if baseline == "mock" else "same-model comparison", "rows": comp,
                           "nexus_concept_coverage": f"{sum(c['nexus_hits'] for c in comp)}/{sum(c['concepts'] for c in comp)}", "baseline_concept_coverage": f"{sum(c['baseline_hits'] for c in comp)}/{sum(c['concepts'] for c in comp)}"}
    else:
        out["baseline"] = {"status": "BLOCKED", "reason": "No model provider was configured for this run; a same-model baseline comparison was not performed."}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="evaluations.run")
    ap.add_argument("--baseline", choices=["ollama", "openai", "mock"])
    ap.add_argument("--model")
    ap.add_argument("--allow-remote", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "evaluations" / "results.json"))
    args = ap.parse_args(argv)
    result = asyncio.run(run(args.baseline, args.model, args.allow_remote))
    Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf8")
    s = result["summary"]
    print(f"{s['passed']}/{s['cases']} cases passed; deterministic repeats {s['deterministic_repeat_identical']}; integrity {s['integrity_totals']}")
    print("by metric:", json.dumps(s["by_metric"]))
    for r in result["cases"]:
        if not r["passed"]:
            print(f"FAIL {r['id']}: " + "; ".join(c["expect"] + (f" (actual {c.get('actual')})" if "actual" in c else "") for c in r["checks"] if not c["ok"]))
    print("baseline:", json.dumps({k: v for k, v in result["baseline"].items() if k != "rows"}))
    return 0 if s["passed"] == s["cases"] else 1


if __name__ == "__main__":
    sys.exit(main())
