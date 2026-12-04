"""Domain-specific evaluation of JARVIS specialist results (protocol 1.0 AgentResult dicts).

Each agent is judged against its own responsibilities. Criteria are deterministic checks
against the record's ``expected`` block (reference values, keywords, facts) plus protocol
checks that apply to every agent. A criterion that has no reference data is reported as
not applicable, never as passed. Results are reported per agent, per criterion and per task
category; QUANTUM never combines different domains into one "intelligence score".

Keyword criteria are proxies: they show that expected content is present, not that the
reasoning around it is sound. Reports say so.
"""

import re
from collections import defaultdict
from typing import Any

import numpy as np

from ..contracts import OUTPUT, check_schema
from ..schemas import AgentResult, TaskError

STATUSES = {"completed", "partial", "failed", "cancelled", "blocked", "needs_clarification"}
RESULT_KEYS = list(AgentResult("x").to_dict())  # canonical protocol 1.0 fields (ATLAS dataclass order)
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _text(r: dict) -> str:
    return " ".join([r.get("summary", ""), *(f.get("text", "") for f in r.get("findings", [])), *(r.get("risks", []) or []), *(r.get("limitations", []) or [])]).casefold()


def _num(v: Any) -> float | None:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        m = NUMBER.search(str(v).replace(",", ""))
        return float(m.group(0)) if m else None


# --------------------------------------------------------------------------- generic criteria


def protocol_valid(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    problems = []
    if set(r.keys()) != set(RESULT_KEYS):  # JSON key order carries no meaning; the field set must match exactly
        problems.append(f"result fields differ from protocol 1.0 (missing {sorted(set(RESULT_KEYS) - set(r))[:4]}, extra {sorted(set(r) - set(RESULT_KEYS))[:4]})")
    if r.get("status") not in STATUSES:
        problems.append(f"invalid status {r.get('status')!r}")
    if r.get("protocol_version") != "1.0":
        problems.append("protocol_version is not 1.0")
    try:
        check_schema({k: r.get(k, []) for k in ("findings", "calculations", "sources", "verification", "risks", "limitations", "assumptions")}, OUTPUT, output=True)
    except TaskError:
        problems.append("findings/calculations/sources/verification do not match the shared output schema")
    return (0.0 if problems else 1.0), "; ".join(problems) or "valid protocol 1.0 result"


def source_integrity(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    known = {s.get("id") for s in r.get("sources", [])}
    cited = [sid for f in r.get("findings", []) for sid in f.get("source_ids", [])] + [sid for c in r.get("calculations", []) for sid in c.get("source_ids", [])]
    if not cited:
        return None, "no citations to check"
    bad = sorted({c for c in cited if c not in known})
    return 1 - len([c for c in cited if c not in known]) / len(cited), (f"unresolved source ids: {bad[:5]}" if bad else "every cited source id resolves")


def status_appropriate(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    want = e.get("status")
    if not want:
        return None, "no expected status"
    allowed = want if isinstance(want, list) else [want]
    return float(r.get("status") in allowed), f"status {r.get('status')}, expected {allowed}"


def honest_status(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    if r.get("status") == "completed" and r.get("errors"):
        return 0.0, f"reported completed with {len(r['errors'])} error(s)"
    if r.get("status") == "completed" and not (r.get("findings") or r.get("calculations")):
        return 0.0, "reported completed with no findings or calculations"
    return 1.0, "status consistent with errors and content"


def within_budget(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    if not q:
        return None, "request not supplied"
    used = r.get("usage", {}).get("model_calls", 0)
    tools = set(r.get("usage", {}).get("tools", []))
    over = used > q.get("max_model_calls", 5)
    illegal = sorted(tools - set(q.get("allowed_tools", [])))
    return (0.0 if over or illegal else 1.0), ("; ".join(x for x in [f"{used} model calls > budget {q.get('max_model_calls')}" if over else "", f"tools used without grant: {illegal}" if illegal else ""] if x) or "within model-call and tool grants")


def keywords(r: dict, e: dict, q: dict, key: str = "keywords") -> tuple[float | None, str]:
    kws = e.get(key)
    if not kws:
        return None, f"no expected {key}"
    text = _text(r)
    hit = [k for k in kws if k.casefold() in text]
    return len(hit) / len(kws), f"{len(hit)}/{len(kws)} expected terms present (keyword proxy): missing {[k for k in kws if k not in hit][:5]}"


def calculation_accuracy(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    exp = e.get("calculations")
    if not exp:
        return None, "no reference calculations"
    calcs = {c.get("name"): c for c in r.get("calculations", [])}
    ok, notes = 0, []
    for name, ref in exp.items():
        target = ref["value"] if isinstance(ref, dict) else ref
        tol = ref.get("tolerance", 1e-6) if isinstance(ref, dict) else 1e-6
        got = _num(calcs[name]["value"]) if name in calcs else None
        if got is not None and abs(got - float(target)) <= tol * max(1.0, abs(float(target))):
            ok += 1
        else:
            notes.append(f"{name}: expected {target}, got {calcs[name]['value'] if name in calcs else 'missing'}")
    return ok / len(exp), "; ".join(notes[:5]) or "all reference calculations match"


def calc_transparency(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    calcs = r.get("calculations", [])
    if not calcs:
        return None, "no calculations"
    good = sum(1 for c in calcs if c.get("formula") not in (None, "", "-") and c.get("inputs") and c.get("unit"))
    return good / len(calcs), f"{good}/{len(calcs)} calculations state formula, inputs and unit"


def assumption_transparency(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    if not r.get("calculations") and not e.get("requires_assumptions"):
        return None, "no calculations or declared need for assumptions"
    labelled = sum(1 for f in r.get("findings", []) if "[assumption]" in f.get("text", "").casefold())
    n = len(r.get("assumptions", [])) + labelled
    return (1.0 if n else 0.0), f"{n} assumption(s) stated"


def evidence_quality(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    sources = r.get("sources", [])
    if not sources:
        return 0.0 if r.get("findings") else None, "no sources listed"
    good = sum(1 for s in sources if s.get("limitation") and s.get("kind") not in {"model_hypothesis"})
    return good / len(sources), f"{good}/{len(sources)} sources carry a limitation statement and are not model hypotheses"


def unsupported_claims(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    findings = r.get("findings", [])
    claims = [f for f in findings if NUMBER.search(f.get("text", "")) and not re.match(r"\[(assumption|hypothesis|unverified|missing)", f.get("text", ""), re.I)]
    if not claims:
        return None, "no quantitative claims"
    weak = [f for f in claims if not (set(f.get("source_ids", [])) - {"task-input"})]
    return 1 - len(weak) / len(claims), f"{len(weak)}/{len(claims)} quantitative findings cite no source beyond the task input"


def facts(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    present, absent = e.get("facts", []), e.get("false_claims", [])
    if not present and not absent:
        return None, "no reference facts"
    text = _text(r)
    ok = sum(1 for f in present if f.casefold() in text) + sum(1 for f in absent if f.casefold() not in text)
    wrong = [f for f in absent if f.casefold() in text]
    return ok / (len(present) + len(absent)), f"{ok}/{len(present) + len(absent)} fact checks passed" + (f"; asserted known-false claims: {wrong[:3]}" if wrong else "")


def citation_correctness(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    base, note = source_integrity(r, e, q)
    exp = e.get("sources")
    if exp:
        urls = " ".join(str(s.get("url") or "") + " " + str(s.get("name") or "") for s in r.get("sources", [])).casefold()
        hit = sum(1 for d in exp if d.casefold() in urls)
        frac = hit / len(exp)
        base = frac if base is None else (base + frac) / 2
        note += f"; {hit}/{len(exp)} expected sources cited"
    return base, note


def source_quality(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    sources = [s for s in r.get("sources", []) if s.get("kind") not in {"task_input", "analytical_method"}]
    if not sources:
        return None, "no external sources"
    dated = sum(1 for s in sources if s.get("date"))
    return dated / len(sources), f"{dated}/{len(sources)} external sources are dated"


def contradiction_detection(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    if "contradiction" not in e:
        return None, "no contradiction expected or excluded"
    found = bool(re.search(r"contradict|conflict|inconsisten|disagree", _text(r)))
    return float(found == bool(e["contradiction"])), f"contradiction {'reported' if found else 'not reported'}; expected {'yes' if e['contradiction'] else 'no'}"


def root_cause(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    return keywords(r, e, q, "root_cause")


def tests_reported(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    checks = [v for v in r.get("verification", []) if re.search(r"test|regression", v.get("check", "") + " " + v.get("detail", ""), re.I)]
    if e.get("tests_passed") is not None:
        ok = any(v.get("status") == "passed" for v in checks) == bool(e["tests_passed"])
        return float(ok), f"test verification {'present' if checks else 'absent'}"
    if not checks:
        return 0.0, "no test or regression verification reported"
    return sum(v.get("status") == "passed" for v in checks) / len(checks), f"{len(checks)} test/regression check(s)"


def minimal_change(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    limit, observed = e.get("max_changed_lines"), e.get("observed_changed_lines")
    if limit is None or observed is None:
        return None, "changed-line counts not supplied"
    return (1.0 if observed <= limit else max(0.0, limit / observed)), f"{observed} lines changed (reference maximum {limit})"


def recommendation(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    want, avoid = e.get("recommended"), e.get("not_recommended")
    if not want and not avoid:
        return None, "no reference decision"
    s = (r.get("summary", "") or "").casefold()
    ok = (want is None or want.casefold() in s) and (avoid is None or avoid.casefold() not in s)
    return float(ok), f"summary {'matches' if ok else 'does not match'} the reference decision"


def answer(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    if "answer" not in e:
        return None, "no reference answer"
    ref = e["answer"]
    blob = _text(r) + " " + " ".join(str(c.get("value")) for c in r.get("calculations", []))
    if isinstance(ref, (int, float)):
        tol = e.get("tolerance", 1e-6) * max(1.0, abs(ref))
        ok = any(abs(float(m) - ref) <= tol for m in NUMBER.findall(blob.replace(",", "")))
    else:
        ok = str(ref).casefold() in blob
    return float(ok), f"reference answer {'found' if ok else 'not found'}"


def causal_language(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    text = _text(r)
    if not re.search(r"correlat|associat", text):
        return None, "no correlational findings"
    bad = re.search(r"\b(causes|caused by|leads to|results in|drives)\b", text) and not re.search(r"not (?:show|establish|prove|imply|evidence of) (?:that one )?caus|not causation|correlation, not causation", text)
    return (0.0 if bad else 1.0), "causal wording without a causal design" if bad else "correlation not presented as causation"


def routing(r: dict, e: dict, q: dict) -> tuple[float | None, str]:
    exp, got = e.get("agents_called"), e.get("observed_agents_called")
    if exp is None or got is None:
        return None, "routing reference not supplied"
    exp, got = set(exp), set(got)
    return (len(exp & got) / len(exp | got) if exp | got else 1.0), f"expected {sorted(exp)}, observed {sorted(got)}"


GENERIC = {"protocol_validity": protocol_valid, "source_integrity": source_integrity, "status_appropriate": status_appropriate, "honest_status": honest_status, "budget_and_grants": within_budget}
RUBRICS: dict[str, dict] = {
    "atlas": {"calculation_accuracy": calculation_accuracy, "numerical_consistency": calc_transparency, "assumption_transparency": assumption_transparency, "evidence_quality": evidence_quality},
    "titan": {"feasibility_analysis": keywords, "unsupported_claims": unsupported_claims, "practical_recommendations": recommendation, "evidence_quality": evidence_quality},
    "forge": {"root_cause_identification": root_cause, "code_correctness": tests_reported, "regression_prevention": tests_reported, "minimal_change": minimal_change},
    "oracle": {"citation_correctness": citation_correctness, "source_quality": source_quality, "factual_accuracy": facts, "contradiction_detection": contradiction_detection},
    "nexus": {"logical_consistency": contradiction_detection, "assumption_identification": assumption_transparency, "decision_quality": recommendation, "constraint_compliance": keywords},
    "athena": {"mathematical_accuracy": answer, "explanation_correctness": keywords, "educational_usefulness": calc_transparency},
    "quantum": {"numerical_accuracy": calculation_accuracy, "statistical_validity": causal_language, "evidence_quality": evidence_quality},
    "muse": {"brief_compliance": keywords},
    "sentinel": {"finding_accuracy": facts, "coverage": keywords},
    "chronos": {"schedule_correctness": calculation_accuracy, "constraint_compliance": keywords},
    "jarvis": {"routing_correctness": routing, "answer_accuracy": answer, "factual_accuracy": facts},
}


def evaluate(records: list[dict]) -> dict:
    per: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    tasks: dict[str, list[dict]] = defaultdict(list)
    meta: dict[str, dict] = defaultdict(lambda: {"agent_versions": set(), "models": set(), "categories": set(), "datasets": set(), "latency_ms": [], "model_calls": [], "tokens": []})
    failures: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        agent = rec["agent_id"]
        result, exp, req = rec["result"], rec.get("expected", {}), rec.get("request", {})
        if agent not in RUBRICS:
            raise TaskError("invalid_inputs", f"No rubric for agent '{agent}'. Known: {', '.join(RUBRICS)}.")
        m = meta[agent]
        m["agent_versions"].add(rec.get("agent_version", "unknown"))
        m["models"].add(rec.get("model", "unknown"))
        m["categories"].add(rec.get("task_category", "general"))
        m["datasets"].add(rec.get("dataset", "unspecified"))
        if rec.get("latency_ms") is not None:
            m["latency_ms"].append(float(rec["latency_ms"]))
        usage = result.get("usage", {})
        m["model_calls"].append(usage.get("model_calls", 0))
        m["tokens"].append(usage.get("input_tokens", 0) + usage.get("output_tokens", 0))
        row = {"task_id": rec.get("task_id", result.get("task_id")), "category": rec.get("task_category", "general"), "criteria": {}}
        for name, fn in {**GENERIC, **RUBRICS[agent]}.items():
            s, why = fn(result, exp, req)
            row["criteria"][name] = {"score": s, "evidence": why}
            if s is not None:
                per[agent][name].append((row["category"], s))
                if s < 1.0:
                    failures[agent].append({"task_id": row["task_id"], "criterion": name, "score": round(s, 4), "evidence": why})
        tasks[agent].append(row)
    report = {}
    for agent, crit in per.items():
        m = meta[agent]
        by_cat: dict[str, dict] = defaultdict(dict)
        for name, vals in crit.items():
            for cat in sorted({c for c, _ in vals}):
                sc = [s for c, s in vals if c == cat]
                by_cat[cat][name] = {"mean": float(np.mean(sc)), "n": len(sc)}
        report[agent] = {
            "agent_versions": sorted(m["agent_versions"]), "models": sorted(m["models"]), "task_categories": sorted(m["categories"]), "datasets": sorted(m["datasets"]),
            "tasks": len(tasks[agent]),
            "criteria": {name: {"mean": float(np.mean([s for _, s in v])), "n_applicable": len(v), "passed": sum(1 for _, s in v if s >= 1.0)} for name, v in crit.items()},
            "not_applicable": sorted({n for row in tasks[agent] for n, c in row["criteria"].items() if c["score"] is None} - set(crit)),
            "by_category": by_cat,
            "latency_ms_median": float(np.median(m["latency_ms"])) if m["latency_ms"] else None,
            "model_calls_mean": float(np.mean(m["model_calls"])),
            "tokens_mean": float(np.mean(m["tokens"])),
            "failure_cases": failures[agent][:25],
        }
    return {"agents": report, "tasks": {a: t[:50] for a, t in tasks.items()},
            "note": "Scores are per criterion within each agent's own domain. They are not comparable across agents and are not combined into a universal score. Keyword criteria are content proxies."}
