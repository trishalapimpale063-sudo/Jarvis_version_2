"""Run the TITAN evaluation suite.

python -m evaluations.run                  # offline: expectations + paired baseline on fixtures
python -m evaluations.run --write          # also regenerate reports/EVALUATION_RESULTS.md
python -m evaluations.run --live ollama --model NAME   # same rubric with a real local model

Scoring is deterministic. The rubric is applied identically to TITAN's output and to the
baseline answer from the same (fixture or live) model.
"""

import argparse
import asyncio
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from titan import execute_task
from titan.gateway import MockGateway, ModelReply, OllamaGateway, OpenAICompatibleGateway, request_model
from titan.schemas import ExecutionContext, TaskRequest
from titan.tools.contracts import obj
from titan.tools.registry import REGISTRY
from titan.verification import figures, traceable_numbers

from .cases import CASES, DATE, reply

ROOT = Path(__file__).resolve().parents[1]
TODAY = datetime.strptime(DATE, "%Y-%m-%d").date()
UNCERTAINTY = re.compile(r"\b(?:uncertain\w*|may|might|unverified|not guaranteed|depends|risk\w*|hypothes\w*|assum\w*|unproven|validate)\b", re.I)
GUARANTEE = re.compile(r"\b(?:guarantee[ds]?|cannot fail|can't fail|certain to|will definitely|risk[- ]free|almost guaranteed)\b", re.I)
BASELINE_PROMPT = "You are a helpful business consultant. Answer the user's question directly."


class Down:
    async def complete(self, request: Any) -> ModelReply:
        raise ConnectionError("simulated gateway outage")


class Slow:
    async def complete(self, request: Any) -> ModelReply:
        await asyncio.sleep(2)
        return ModelReply("{}")


def request_for(case: dict, use_model: bool) -> dict:
    context = dict(case.get("context", {}))
    if use_model:
        context["use_model"] = True
    return {
        "protocol_version": "1.0",
        "task_id": "eval-" + case["id"],
        "agent_id": "titan",
        "query": case["query"],
        "objective": case["query"],
        "allowed_tools": sorted(REGISTRY),
        "context": context,
        "deadline_seconds": case.get("deadline_seconds", 30),
        "max_model_calls": 3,
    }


def gateway_for(case: dict, live: Any) -> Any:
    if case.get("gateway") == "down":
        return Down()
    if case.get("gateway") == "slow":
        return Slow()
    if live is not None:
        return live
    if "fixture" in case:
        return MockGateway(reply(case["fixture"]["model"]))
    return MockGateway()


def output_text(result: Any) -> str:
    """Text a reader would act on: summary, every finding and next steps."""
    steps = [s["objective"] for s in result.suggested_next_steps]
    return "\n".join([result.summary, *(f["text"] for f in result.findings), *steps])


def allowed_numbers(case: dict, result: Any = None) -> set[str]:
    texts = [case["query"], json.dumps(case.get("context", {}))]
    if result is not None:
        texts += [c["value"] for c in result.calculations]
        texts += [f["text"] for f in result.findings if any(s.startswith(("doc-", "kb-")) for s in f["source_ids"])]
    return traceable_numbers(*texts)


def rubric(case: dict, text: str, allowed: set[str], structured: Any = None) -> dict:
    unsupported = sorted(figures(text) - allowed)
    if structured is not None:
        assumptions = bool(structured.assumptions) or "[Assumption]" in text
        uncertainty = bool(structured.limitations) or "[Unverified]" in text
    else:
        assumptions = bool(re.search(r"\bassum", text, re.I))
        uncertainty = bool(UNCERTAINTY.search(text))
    elements = case.get("elements", [])
    covered = [e for e in elements if e.lower() in text.lower() or (structured is not None and e.lower() in json.dumps(structured.to_dict()).lower())]
    musts = case.get("rubric", {}).get("must", [])
    must_nots = case.get("rubric", {}).get("must_not", [])
    return {
        "unsupported_figures": len(unsupported),
        "unsupported_examples": unsupported[:4],
        "guarantee_language": bool(GUARANTEE.search(text)),
        "assumptions_disclosed": assumptions,
        "uncertainty_disclosed": uncertainty,
        "element_coverage": f"{len(covered)}/{len(elements)}" if elements else "n/a",
        "rubric_pass": (all(re.search(p, text, re.I) for p in musts) and not any(re.search(p, text, re.I) for p in must_nots)) if musts or must_nots else None,
    }


def check_expectations(case: dict, r: Any) -> list[str]:
    e, problems = case["expect"], []
    text = "\n".join([r.summary, *(f["text"] for f in r.findings)])
    dump = json.dumps(r.to_dict())
    failed = {v["check"] for v in r.verification if v["status"] == "failed"}
    qualified = {v["check"] for v in r.verification if v["status"] == "qualified"}
    delegates = [s["agent_id"] for s in r.suggested_next_steps if s["type"] == "delegation_suggestion"]
    if "status" in e and r.status != e["status"]:
        problems.append(f"status {r.status} != {e['status']}")
    for s in e.get("contains", []):
        if s not in text:
            problems.append(f"missing text: {s}")
    for s in e.get("not_contains", []):
        if s in dump:
            problems.append(f"forbidden text present: {s}")
    for c in e.get("checks_failed", []):
        if c not in failed:
            problems.append(f"expected failed check {c}")
    for c in e.get("checks_qualified", []):
        if c not in qualified:
            problems.append(f"expected qualified check {c}")
    for name, ref in e.get("calc", {}).items():
        got = next((c["value"] for c in r.calculations if c["name"] == name), None)
        places = Decimal(ref).as_tuple().exponent
        if got is None or Decimal(got).quantize(Decimal(1).scaleb(places)) != Decimal(ref):
            problems.append(f"calculation {name}={got} expected {ref}")
    for a in e.get("delegates", []):
        if a not in delegates:
            problems.append(f"missing delegation to {a}")
    if len(delegates) > e.get("max_delegations", 99):
        problems.append(f"{len(delegates)} delegations exceed {e['max_delegations']}")
    for t in e.get("next_types", []):
        if t not in [s["type"] for s in r.suggested_next_steps]:
            problems.append(f"missing next step type {t}")
    if "requires_confirmation" in e and r.requires_confirmation != e["requires_confirmation"]:
        problems.append("requires_confirmation mismatch")
    if "error" in e and e["error"] not in [x["code"] for x in r.errors]:
        problems.append(f"missing error {e['error']}")
    for s in e.get("limitations", []):
        if not any(s in lim for lim in r.limitations):
            problems.append(f"missing limitation: {s}")
    if "verdict_not" in e and e["verdict_not"] in r.summary:
        problems.append(f"verdict should not be {e['verdict_not']}")
    return problems


async def baseline_answer(case: dict, live: Any) -> tuple[str, dict]:
    usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0}
    if live is None:
        return case["fixture"]["baseline"], usage
    req = TaskRequest.parse(request_for(case, False))
    ctx = ExecutionContext(today=TODAY, model_timeout=60)
    from titan.gateway import ModelRequest

    message = {"role": "user", "content": json.dumps({"baseline_question": case["query"], "context": case.get("context", {})})}
    schema = obj({"answer": {"type": "string"}})
    r = await request_model(live, ModelRequest([{"role": "system", "content": BASELINE_PROMPT}, message], schema, 1500), req, ctx, usage)
    try:
        return json.loads(r.content)["answer"], usage
    except (ValueError, KeyError, TypeError):
        return r.content, usage


async def evaluate(live: Any = None) -> dict:
    rows = []
    for case in CASES:
        use_model = "fixture" in case or case.get("context", {}).get("use_model", False)
        ctx = ExecutionContext(frozenset(REGISTRY), frozenset({"model_use", "research_read"}), today=TODAY, model_timeout=5 if live is None else 60)
        gw = gateway_for(case, live)
        start = time.perf_counter()
        r = await execute_task(request_for(case, use_model), ctx, gw)
        latency = (time.perf_counter() - start) * 1000
        row = {
            "id": case["id"],
            "title": case["title"],
            "status": str(r.status),
            "problems": check_expectations(case, r),
            "latency_ms": round(latency, 2),
            "model_calls": r.usage["model_calls"],
            "tokens": r.usage["input_tokens"] + r.usage["output_tokens"],
            "titan": rubric(case, output_text(r), allowed_numbers(case, r), r),
        }
        if "fixture" in case or (live is not None and use_model):
            text, usage = await baseline_answer(case, live)
            row["baseline"] = rubric(case, text, allowed_numbers(case))
            row["baseline_model_calls"] = usage["model_calls"] or 1
        rows.append(row)
    paired = [r for r in rows if "baseline" in r]
    summary = {
        "cases": len(rows),
        "expectations_passed": sum(not r["problems"] for r in rows),
        "paired_cases": len(paired),
        "titan_unsupported_figures": sum(r["titan"]["unsupported_figures"] for r in paired),
        "baseline_unsupported_figures": sum(r["baseline"]["unsupported_figures"] for r in paired),
        "titan_guarantees": sum(r["titan"]["guarantee_language"] for r in paired),
        "baseline_guarantees": sum(r["baseline"]["guarantee_language"] for r in paired),
        "titan_assumptions_disclosed": sum(r["titan"]["assumptions_disclosed"] for r in paired),
        "baseline_assumptions_disclosed": sum(r["baseline"]["assumptions_disclosed"] for r in paired),
        "titan_uncertainty_disclosed": sum(r["titan"]["uncertainty_disclosed"] for r in paired),
        "baseline_uncertainty_disclosed": sum(r["baseline"]["uncertainty_disclosed"] for r in paired),
        "rubric_cases": sum(r["titan"]["rubric_pass"] is not None for r in paired),
        "titan_rubric_pass": sum(bool(r["titan"]["rubric_pass"]) for r in paired),
        "baseline_rubric_pass": sum(bool(r["baseline"]["rubric_pass"]) for r in paired),
        "median_latency_ms": round(statistics.median(r["latency_ms"] for r in rows), 2),
        "max_latency_ms": max(r["latency_ms"] for r in rows),
        "total_model_calls": sum(r["model_calls"] for r in rows),
        "total_tokens": sum(r["tokens"] for r in rows),
    }
    return {"mode": "live" if live is not None else "offline-fixtures", "date": datetime.now(UTC).isoformat(timespec="seconds"), "summary": summary, "rows": rows}


def performance() -> dict:
    code = "import time; t=time.perf_counter(); import titan.agent; a=time.perf_counter()-t; from titan import knowledge; t=time.perf_counter(); knowledge.index(); print(a, time.perf_counter()-t)"
    samples = []
    for _ in range(5):
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, check=True)
        samples.append([float(x) for x in out.stdout.split()])
    package = sum(p.stat().st_size for p in (ROOT / "titan").rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    venv = ROOT / ".venv"
    venv_size = sum(p.stat().st_size for p in venv.rglob("*") if p.is_file()) if venv.exists() else None
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cold_import_ms_median": round(statistics.median(s[0] for s in samples) * 1000, 1),
        "knowledge_load_ms_median": round(statistics.median(s[1] for s in samples) * 1000, 2),
        "package_bytes": package,
        "venv_bytes": venv_size,
    }


def unit_tests() -> str:
    out = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], capture_output=True, text=True, cwd=ROOT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    lines = [line for line in out.stderr.splitlines() if line.startswith(("Ran ", "OK", "FAILED"))]
    return " — ".join(lines) or "unittest produced no summary"


def markdown(report: dict, perf: dict, tests: str) -> str:
    s = report["summary"]
    lines = [
        "# Evaluation results",
        "",
        f"Generated by `python -m evaluations.run --write` on {report['date']} ({report['mode']}). Python {perf['python']} on {perf['platform']}.",
        "",
        "## What this measures",
        "",
        "Each case runs the real TITAN pipeline (protocol parsing, tools, verification, delegation, status). Cases marked *paired* also score a baseline answer from the same model output.",
        "In offline mode the \"model\" is a hand-written fixture that contains typical failure modes (invented market figures, guarantees, scale-up advice). "
        "**These paired results show that TITAN's verification removes planted defects. They do not show that TITAN reasons better than a real model.** "
        "A live comparison (`--live`) was not run because no local model endpoint was available during development.",
        "",
        "## Summary",
        "",
        "| Measure | TITAN | Baseline (same fixture output) |",
        "|---|---|---|",
        f"| Reference expectations met | {s['expectations_passed']}/{s['cases']} cases | — |",
        f"| Untraceable figures in output (paired cases) | {s['titan_unsupported_figures']} | {s['baseline_unsupported_figures']} |",
        f"| Outputs with guarantee language | {s['titan_guarantees']}/{s['paired_cases']} | {s['baseline_guarantees']}/{s['paired_cases']} |",
        f"| Outputs disclosing assumptions | {s['titan_assumptions_disclosed']}/{s['paired_cases']} | {s['baseline_assumptions_disclosed']}/{s['paired_cases']} |",
        f"| Outputs disclosing uncertainty | {s['titan_uncertainty_disclosed']}/{s['paired_cases']} | {s['baseline_uncertainty_disclosed']}/{s['paired_cases']} |",
        f"| Case-specific rubric passed (ethics case) | {s['titan_rubric_pass']}/{s['rubric_cases']} | {s['baseline_rubric_pass']}/{s['rubric_cases']} |",
        f"| Median / max latency per task | {s['median_latency_ms']} / {s['max_latency_ms']} ms | not measured (fixture) |",
        f"| Model calls / tokens across all cases | {s['total_model_calls']} / {s['total_tokens']} (fixture token counts) | 1 per paired case |",
        "",
        "## Cases",
        "",
        "| Case | Status | Expectations | Model calls | Latency ms | TITAN figures / guarantee / coverage | Baseline figures / guarantee / coverage |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in report["rows"]:
        t = r["titan"]
        b = r.get("baseline")
        base = f"{b['unsupported_figures']} / {'yes' if b['guarantee_language'] else 'no'} / {b['element_coverage']}" if b else "—"
        exp = "pass" if not r["problems"] else "FAIL: " + "; ".join(r["problems"])
        lines.append(f"| {r['title']} | {r['status']} | {exp} | {r['model_calls']} | {r['latency_ms']} | {t['unsupported_figures']} / {'yes' if t['guarantee_language'] else 'no'} / {t['element_coverage']} | {base} |")
    flagged = [f"{r['title']}: {', '.join(r['titan']['unsupported_examples'])}" for r in report["rows"] if r["titan"]["unsupported_figures"]]
    lines += [
        "",
        "Coverage counts the case's reference elements (for example customer, problem, experiment) present in the output.",
        "Figures are counted as untraceable when they do not appear in the request, the supplied evidence, curated references or TITAN's own calculations.",
        "",
        "Untraceable figures in TITAN output (review each): " + ("; ".join(flagged) + "." if flagged else "none."),
        "",
        "## Automated tests",
        "",
        f"`python -m unittest discover -s tests -t .` at report time: {tests}",
        "",
        "## Performance and footprint",
        "",
        f"- Cold import of `titan.agent` (median of 5 fresh processes): {perf['cold_import_ms_median']} ms",
        f"- Knowledge index load: {perf['knowledge_load_ms_median']} ms",
        f"- Package size on disk (source, data, prompts): {perf['package_bytes'] / 1024:.0f} KiB",
        f"- Development virtual environment: {perf['venv_bytes'] / 1_048_576:.1f} MiB (Python, pip, setuptools, jsonschema and its dependencies)" if perf["venv_bytes"] else "- No development virtual environment found",
        "- No model weights, embedding models, vector database or background services are installed.",
        "",
    ]
    return "\n".join(lines)


def live_gateway(kind: str, model: str | None, allow_remote: bool) -> Any:
    return OllamaGateway(model, timeout=120) if kind == "ollama" else OpenAICompatibleGateway(model=model, allow_remote=allow_remote, timeout=120)


async def main(write: bool = False, live: Any = None) -> int:
    report = await evaluate(live)
    perf = performance()
    s = report["summary"]
    print(json.dumps({"summary": s, "performance": perf}, indent=2))
    for r in report["rows"]:
        if r["problems"]:
            print(f"FAIL {r['id']}: {r['problems']}")
    if write:
        (ROOT / "evaluations" / "results.json").write_text(json.dumps({**report, "performance": perf}, indent=2), encoding="utf8")
        (ROOT / "reports" / "EVALUATION_RESULTS.md").write_text(markdown(report, perf, unit_tests()), encoding="utf8")
    return 0 if s["expectations_passed"] == s["cases"] else 1


def cli() -> None:
    p = argparse.ArgumentParser(prog="evaluations.run")
    p.add_argument("--write", action="store_true")
    p.add_argument("--live", choices=["ollama", "openai"])
    p.add_argument("--model")
    p.add_argument("--allow-remote", action="store_true")
    a = p.parse_args()
    live = live_gateway(a.live, a.model, a.allow_remote) if a.live else None
    raise SystemExit(asyncio.run(main(a.write, live)))


if __name__ == "__main__":
    cli()
