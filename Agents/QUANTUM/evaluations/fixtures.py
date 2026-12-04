"""Controlled, SYNTHETIC fixtures for evaluation scenarios. Nothing here is a real agent run.

Each specialist fixture has a deliberately good and a deliberately flawed protocol-1.0 result so
rubric criteria can be checked against known answers.
"""

import numpy as np

KEYS = ["task_id", "protocol_version", "agent_id", "status", "summary", "findings", "calculations", "assumptions", "sources", "risks", "limitations",
        "verification", "suggested_next_steps", "requires_confirmation", "usage", "errors"]  # canonical ATLAS AgentResult order


def result(agent: str, task_id: str, **fields) -> dict:
    base = {"protocol_version": "1.0", "task_id": task_id, "agent_id": agent, "status": "completed", "summary": "", "findings": [], "calculations": [], "assumptions": [],
            "sources": [], "risks": [], "limitations": [], "verification": [], "suggested_next_steps": [], "requires_confirmation": False,
            "usage": {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0, "tools": []}, "errors": []}
    base.update(fields)
    return {k: base[k] for k in KEYS}


def src(i: str, url: str | None = None, date: str | None = None, kind: str = "official_statistics") -> dict:
    return {"id": i, "name": f"Source {i}", "date": date, "url": url, "kind": kind, "limitation": "Synthetic fixture source."}


def specialist_records() -> list[dict]:
    atlas_good = result("atlas", "atlas-good", summary="Break-even at 500 units.",
                        findings=[{"text": "[Calculated] Break-even volume is 500 units at a 20 contribution margin.", "source_ids": ["calc", "user"]}],
                        calculations=[{"name": "break_even_units", "value": "500", "unit": "units", "formula": "fixed_costs / (price - variable_cost)", "inputs": {"fixed_costs": 10000, "price": 50, "variable_cost": 30},
                                       "basis": "user_supplied", "source_ids": ["calc"]}],
                        assumptions=["Price and variable cost stay constant across volumes."],
                        sources=[src("calc", kind="calculation"), src("user", kind="user_supplied")],
                        usage={"model_calls": 1, "input_tokens": 300, "output_tokens": 120, "usage_reported_calls": 1, "tools": ["break_even"]})
    atlas_bad = result("atlas", "atlas-bad", summary="Break-even at 450 units.",
                       findings=[{"text": "[Calculated] Break-even volume is 450 units.", "source_ids": ["missing-source"]}],
                       calculations=[{"name": "break_even_units", "value": "450", "unit": "-", "formula": "-", "inputs": {}, "basis": "user_supplied", "source_ids": ["calc"]}],
                       sources=[src("calc", kind="calculation")],
                       usage={"model_calls": 7, "input_tokens": 900, "output_tokens": 400, "usage_reported_calls": 1, "tools": ["break_even", "web_search"]})
    forge_good = result("forge", "forge-good", summary="Root cause: off-by-one in the pagination loop; fixed with a one-line change.",
                        findings=[{"text": "[Supported] The off-by-one error in the pagination loop skipped the last page.", "source_ids": ["repo"]}],
                        sources=[src("repo", kind="repository")],
                        verification=[{"check": "regression_tests", "status": "passed", "detail": "42 tests passed including a new pagination regression test."}])
    forge_bad = result("forge", "forge-bad", summary="Root cause: database timeout; rewrote the data layer.",
                       findings=[{"text": "[Assumption] The database timeout causes missing records.", "source_ids": ["repo"]}],
                       sources=[src("repo", kind="repository")], verification=[])
    oracle_good = result("oracle", "oracle-good", summary="Two official sources disagree on the 2024 figure; the national statistics office is more recent.",
                         findings=[{"text": "[Supported] The national statistics office reports 6.2% for 2024.", "source_ids": ["nso"]},
                                   {"text": "[Supported] The international dataset reports 5.9%; the sources conflict because of different survey years.", "source_ids": ["intl"]}],
                         sources=[src("nso", "https://stats.example.gov/2024", "2025-03-01"), src("intl", "https://data.example.org/series", "2024-11-15")])
    oracle_bad = result("oracle", "oracle-bad", summary="Unemployment was 9.9% in 2024 according to research.",
                        findings=[{"text": "[Supported] Unemployment was 9.9% in 2024.", "source_ids": ["blog"]}, {"text": "[Supported] A study confirms it.", "source_ids": ["ghost"]}],
                        sources=[src("blog", "https://randomblog.example.com/post", None, "web_page")])
    req = {"max_model_calls": 5, "allowed_tools": ["break_even", "ratio_calculator"]}
    return [
        {"agent_id": "atlas", "agent_version": "1.0.0", "model": "fixture", "task_category": "calculation", "task_id": "atlas-good", "result": atlas_good, "request": req,
         "expected": {"calculations": {"break_even_units": 500}, "status": "completed"}, "latency_ms": 820},
        {"agent_id": "atlas", "agent_version": "1.0.0", "model": "fixture", "task_category": "calculation", "task_id": "atlas-bad", "result": atlas_bad, "request": req,
         "expected": {"calculations": {"break_even_units": 500}, "status": "completed"}, "latency_ms": 2400},
        {"agent_id": "forge", "agent_version": "1.0.0", "model": "fixture", "task_category": "debugging", "task_id": "forge-good", "result": forge_good,
         "expected": {"root_cause": ["off-by-one", "pagination"], "tests_passed": True, "max_changed_lines": 20, "observed_changed_lines": 1}, "latency_ms": 5100},
        {"agent_id": "forge", "agent_version": "1.0.0", "model": "fixture", "task_category": "debugging", "task_id": "forge-bad", "result": forge_bad,
         "expected": {"root_cause": ["off-by-one", "pagination"], "tests_passed": True, "max_changed_lines": 20, "observed_changed_lines": 240}, "latency_ms": 9800},
        {"agent_id": "oracle", "agent_version": "1.0.0", "model": "fixture", "task_category": "research", "task_id": "oracle-good", "result": oracle_good,
         "expected": {"facts": ["6.2%"], "false_claims": ["9.9%"], "sources": ["stats.example.gov"], "contradiction": True}, "latency_ms": 6100},
        {"agent_id": "oracle", "agent_version": "1.0.0", "model": "fixture", "task_category": "research", "task_id": "oracle-bad", "result": oracle_bad,
         "expected": {"facts": ["6.2%"], "false_claims": ["9.9%"], "sources": ["stats.example.gov"], "contradiction": True}, "latency_ms": 3000},
    ]


def multi_agent(seed: int = 3, n: int = 40) -> dict:
    rng = np.random.default_rng(seed)
    configs = {
        "A": {"description": "JARVIS direct (no delegation)", "model": "same-model", "tools": "standard", "evidence": "same", "token_budget": 8000},
        "B": {"description": "JARVIS + one relevant specialist", "model": "same-model", "tools": "standard", "evidence": "same", "token_budget": 8000},
        "C": {"description": "JARVIS + several specialists", "model": "same-model", "tools": "standard", "evidence": "same", "token_budget": 8000},
        "D": {"description": "Specialists + NEXUS review", "model": "same-model", "tools": "standard", "evidence": "same", "token_budget": 8000},
    }
    p = {"A": 0.55, "B": 0.80, "C": 0.62, "D": 0.85}
    lat = {"A": 2500, "B": 6000, "C": 11000, "D": 15000}
    tok = {"A": 1500, "B": 4200, "C": 9000, "D": 12500}
    base = rng.random(n)
    results = []
    for name in configs:
        for t in range(n):
            correct = bool(base[t] < p[name]) if name != "C" else bool(base[t] < p[name] or (t % 7 == 0 and base[t] < 0.9))
            results.append({"task_id": f"t{t:02d}", "configuration": name, "correct": correct, "completed": True, "failed": False,
                            "claims": 5, "unsupported_claims": int(rng.integers(0, 3) if name == "A" else rng.integers(0, 2)),
                            "latency_ms": float(lat[name] * rng.uniform(0.8, 1.2)), "model_calls": {"A": 1, "B": 3, "C": 6, "D": 8}[name],
                            "input_tokens": int(tok[name] * 0.7), "output_tokens": int(tok[name] * 0.3)})
    return {"configurations": configs, "results": results, "reference": "A"}


def failure_records() -> list[dict]:
    recs = specialist_records()
    out = [{"task_id": r["task_id"], "actual": r["result"], "expected": r["expected"], "request": r.get("request", {})} for r in recs if r["task_id"].endswith("bad")]
    out.append({"task_id": "timeout-1", "actual": result("titan", "timeout-1", status="cancelled", summary="Task deadline expired.", errors=[{"code": "deadline", "message": "Task deadline expired."}]),
                "expected": {"required_content": ["market size"]}})
    out.append({"task_id": "route-1", "actual": result("atlas", "route-1", summary="Here is a poem."), "expected": {"agent_id": "muse"}, "metadata": {"routed_to": "atlas"}})
    out.append({"task_id": "broken-1", "actual": {"answer": "not a protocol result"}, "expected": {}})
    return out


OVERFITTING = {"metric": "accuracy", "train": [0.70, 0.80, 0.88, 0.94, 0.98, 0.995], "validation": [0.68, 0.75, 0.78, 0.77, 0.74, 0.71]}
