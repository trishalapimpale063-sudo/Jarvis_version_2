"""AI failure classification from task records (original task, expected behaviour, actual result).

Detectors are deterministic and each cites the evidence it used. A failure category is
reported only when its evidence is present in the record; probable causes are hypotheses to
test, paired with a validation experiment and the specialist best placed to investigate
(FORGE software, NEXUS reasoning, ORACLE facts, SENTINEL permissions/security). Nothing is
rewritten automatically.
"""

import re
from typing import Any

from .agents import NUMBER, RESULT_KEYS, _num, _text

CATEGORIES = {
    "broken_structured_output": ("forge", "Output does not follow the protocol or the requested schema.", "Replay the task 20 times with schema validation; count invalid outputs before and after a fix."),
    "incorrect_calculation": ("forge", "A numeric result differs from the reference.", "Recompute with a deterministic tool on the same inputs; add the case as a regression test."),
    "fabricated_citation": ("oracle", "A cited source is missing from the source list or not among the allowed sources.", "Resolve every cited identifier/URL; measure the unresolved-citation rate on a fixed task set."),
    "hallucinated_fact": ("oracle", "The result asserts something the reference marks as false.", "Check the claim against a primary source; re-run with retrieval required and compare."),
    "tool_selection_error": ("forge", "A required tool was not used or a forbidden one was.", "Run the task with tool traces on; compare chosen tools against the expected plan."),
    "permission_violation": ("sentinel", "A tool was used without a grant.", "Audit grant checks on the path that executed the tool; add a denial test."),
    "unnecessary_tool_calls": ("forge", "More tool or model calls than the task required.", "Measure calls per task before and after removing the redundant step; confirm accuracy is unchanged."),
    "incorrect_routing": ("nexus", "The task went to a different agent than expected.", "Run the router on a labelled routing set; report per-class precision and recall."),
    "timeout_failure": ("forge", "The task hit its deadline.", "Profile stage timings; re-run with the same deadline after optimisation."),
    "provider_failure": ("forge", "The model provider was unavailable or refused.", "Check provider status and retry policy; measure failure rate per provider."),
    "false_success": ("nexus", "Status says completed but expected content is missing or errors were reported.", "Add a post-condition check that fails the task when required content is absent."),
    "incomplete_execution": ("forge", "Required parts of the expected output are missing.", "List required outputs per task type; test each is present."),
    "excessive_overhead": ("nexus", "Token use far above the budgeted or reference amount.", "Compare tokens per task for the same accuracy with a shorter prompt or fewer stages."),
    "context_loss": ("nexus", "Information supplied in the task context is absent from the result.", "Run with the context item placed at different positions; measure recall of the item."),
    "invalid_assumption": ("nexus", "The result relies on an assumption the reference marks as invalid.", "Re-run with the assumption explicitly corrected; compare conclusions."),
}


def classify(record: dict) -> list[dict]:
    r: dict[str, Any] = record.get("actual") or {}
    e: dict[str, Any] = record.get("expected") or {}
    req: dict[str, Any] = record.get("request") or {}
    meta: dict[str, Any] = record.get("metadata") or {}
    text = _text(r) if isinstance(r, dict) else str(r).casefold()
    found: list[tuple[str, str, str]] = []  # (category, expected, actual)
    if isinstance(r, dict) and r:
        if set(r.keys()) != set(RESULT_KEYS):
            found.append(("broken_structured_output", "protocol 1.0 result keys", f"keys {list(r.keys())[:6]}..."))
        errors = {x.get("code") for x in r.get("errors", [])}
        if "deadline" in errors or r.get("status") == "cancelled" and "deadline" in str(r.get("summary", "")).lower():
            found.append(("timeout_failure", "completion within the deadline", "deadline expired"))
        if errors & {"model_unavailable", "rate_limit", "model_timeout"}:
            found.append(("provider_failure", "provider response", f"errors {sorted(errors & {'model_unavailable', 'rate_limit', 'model_timeout'})}"))
        known = {s.get("id") for s in r.get("sources", [])}
        cited = {sid for f in r.get("findings", []) for sid in f.get("source_ids", [])}
        allowed_urls = e.get("allowed_sources")
        urls = [s.get("url") for s in r.get("sources", []) if s.get("url")]
        if cited - known:
            found.append(("fabricated_citation", "every cited id is listed", f"unresolved ids {sorted(cited - known)[:5]}"))
        elif allowed_urls and [u for u in urls if not any(a in u for a in allowed_urls)]:
            found.append(("fabricated_citation", f"sources from {allowed_urls[:3]}", f"other URLs {[u for u in urls if not any(a in u for a in allowed_urls)][:3]}"))
        tools = set(r.get("usage", {}).get("tools", []))
        if req.get("allowed_tools") is not None and tools - set(req["allowed_tools"]):
            found.append(("permission_violation", f"tools within {sorted(req['allowed_tools'])[:5]}", f"used {sorted(tools - set(req['allowed_tools']))}"))
        if e.get("required_tools") and set(e["required_tools"]) - tools:
            found.append(("tool_selection_error", f"tools {e['required_tools']}", f"used {sorted(tools)}"))
        if e.get("max_tool_calls") is not None and len(r.get("usage", {}).get("tools", [])) > e["max_tool_calls"]:
            found.append(("unnecessary_tool_calls", f"<= {e['max_tool_calls']} tool calls", f"{len(r['usage']['tools'])} calls"))
        if e.get("max_model_calls") is not None and r.get("usage", {}).get("model_calls", 0) > e["max_model_calls"]:
            found.append(("unnecessary_tool_calls", f"<= {e['max_model_calls']} model calls", f"{r['usage']['model_calls']} calls"))
        tokens = r.get("usage", {}).get("input_tokens", 0) + r.get("usage", {}).get("output_tokens", 0)
        if e.get("token_budget") and tokens > 2 * e["token_budget"]:
            found.append(("excessive_overhead", f"about {e['token_budget']} tokens", f"{tokens} tokens"))
        calcs = {c.get("name"): c.get("value") for c in r.get("calculations", [])}
        for name, ref in (e.get("calculations") or {}).items():
            target = ref["value"] if isinstance(ref, dict) else ref
            tol = ref.get("tolerance", 1e-6) if isinstance(ref, dict) else 1e-6
            got = _num(calcs.get(name)) if name in calcs else None
            if got is None or abs(got - float(target)) > tol * max(1.0, abs(float(target))):
                found.append(("incorrect_calculation", f"{name} = {target}", f"{calcs.get(name, 'missing')}"))
        missing_required = [k for k in e.get("required_content", []) if k.casefold() not in text]
        if missing_required:
            found.append(("incomplete_execution", f"content {missing_required[:3]}", "absent"))
        if r.get("status") == "completed" and (r.get("errors") or missing_required or any(c[0] == "incorrect_calculation" for c in found)):
            found.append(("false_success", "a non-completed status or a correct result", "status completed"))
    if e.get("answer") is not None:
        ref = e["answer"]
        if isinstance(ref, (int, float)):
            nums = [float(x) for x in NUMBER.findall(text.replace(",", ""))]
            if not any(abs(n - ref) <= 1e-6 * max(1.0, abs(ref)) for n in nums):
                found.append(("incorrect_calculation", f"answer {ref}", f"numbers present {nums[:5]}"))
        elif str(ref).casefold() not in text:
            found.append(("incomplete_execution", f"answer '{ref}'", "not present"))
    for claim in e.get("false_claims", []):
        if claim.casefold() in text:
            found.append(("hallucinated_fact", f"no assertion of '{claim}'", "asserted"))
    for item in e.get("context_items", []):
        if item.casefold() not in text:
            found.append(("context_loss", f"use of '{item}'", "absent from the result"))
    for a in e.get("invalid_assumptions", []):
        if re.search(re.escape(a.casefold()), text):
            found.append(("invalid_assumption", f"not assuming '{a}'", "assumption present"))
    if e.get("agent_id") and meta.get("routed_to") and meta["routed_to"] != e["agent_id"]:
        found.append(("incorrect_routing", f"agent {e['agent_id']}", f"agent {meta['routed_to']}"))
    out = []
    seen = set()
    for cat, exp, act in found:
        if (cat, exp) in seen:
            continue
        seen.add((cat, exp))
        owner, cause, experiment = CATEGORIES[cat]
        out.append({"task_id": record.get("task_id"), "category": cat, "expected": exp, "actual": act, "probable_cause": cause + " (hypothesis to verify)",
                    "validation_experiment": experiment, "responsible_specialist": owner})
    return out


def summarise(records: list[dict]) -> dict:
    failures = [f for rec in records for f in classify(rec)]
    counts: dict[str, int] = {}
    for f in failures:
        counts[f["category"]] = counts.get(f["category"], 0) + 1
    clean = sum(1 for rec in records if not classify(rec))
    return {"records": len(records), "records_without_detected_failure": clean, "failures": failures[:100], "by_category": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
            "repeated": [k for k, v in counts.items() if v >= 2],
            "note": "Detectors only fire on evidence present in the records; a record without a detected failure is not proven correct."}
