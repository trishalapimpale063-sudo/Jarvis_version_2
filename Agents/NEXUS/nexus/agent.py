"""Public entry point. All authority comes from the host context, never from task data.

Workflow (reports/ARCHITECTURE.md): screen -> bounded-review check -> approved memory ->
mode selection and plan -> grant preflight -> deterministic tools -> optional model
extraction -> method references -> optional deep critique -> synthesis (recommendation
only when justified, conditions for change, next steps) -> delegation cap -> status.
"""

import asyncio
import time
from dataclasses import replace
from typing import Any

from . import knowledge
from .collaboration import cap, suggest
from .contracts import LABEL, METHOD, PATTERN, TASK_INPUT, check, check_schema, finding, merge, step
from .memory import constraint_conflicts
from .model_assist import classify, critique, extract
from .numeric import fmt, pct
from .registry import REGISTRY
from .safety import harmful, outside_authority, sensitive
from .schemas import AgentResult, ExecutionContext, Status, TaskError, TaskRequest, valid_id
from .workflow import MODES, Plan, plan

LIMITS = {"findings": 120, "calculations": 250, "sources": 100, "verification": 120, "risks": 100, "limitations": 100, "assumptions": 100}
STEP_ORDER = ("action_proposal", "clarification_question", "validation_experiment", "delegation_suggestion")


def permitted(name: str, req: TaskRequest, ctx: ExecutionContext) -> None:
    spec = REGISTRY.get(name)
    if spec is None:
        raise TaskError("unknown_tool", f"NEXUS has no tool named {name}.", Status.BLOCKED)
    if name not in req.allowed_tools or name not in ctx.allowed_tools:
        raise TaskError("tool_denied", f"The tool {name} lacks a task or host grant.", Status.BLOCKED)
    if spec.permission and spec.permission not in ctx.permissions:
        raise TaskError("permission_denied", f"The host permission {spec.permission} required by {name} is missing.", Status.BLOCKED)


async def call_tool(name: str, inputs: dict, ctx: ExecutionContext, result: AgentResult, state: dict) -> None:
    if ctx.cancel is not None and ctx.cancel.is_set():
        raise asyncio.CancelledError
    spec = REGISTRY[name]
    check_schema(inputs, spec.inputs)
    if getattr(ctx, "admit_tool", None):
        ctx.admit_tool(name)
    out = await asyncio.to_thread(spec.run, inputs)
    meta = out.pop("meta", None)
    for v in out["verification"]:
        v["check"] = ("subject:" + v["check"])[:240]  # checks about the analysed material, not about NEXUS itself
    merge(result, out)
    result.usage["tools"].append(name)
    state.setdefault(name, []).append((inputs, meta))


def memory_record(ctx: ExecutionContext, key: Any) -> dict:
    if not valid_id(key) or "memory_read" not in ctx.permissions or key not in ctx.approved_memory_ids or ctx.memory is None:
        raise TaskError("memory_denied", "The host must grant memory_read and approve this specific memory item.", Status.BLOCKED)
    item = ctx.memory.get(key)
    if not item:
        raise TaskError("missing_memory", f"Approved memory item {key} was not found or has expired.")
    return item


def apply_memory(req: TaskRequest, ctx: ExecutionContext, result: AgentResult) -> TaskRequest:
    context = dict(req.context)
    ids = context.pop("memory_ids", [])
    if not isinstance(ids, list) or len(ids) > 10:
        raise TaskError("context_fields", "memory_ids must be a list of up to ten approved IDs.")
    stored_constraints = []
    for key in ids:
        item = memory_record(ctx, key)
        p, kind, ref = item["payload"], item["kind"], f"memory-{item['id']}-v{item['version']}"
        result.sources.append({"id": ref, "name": f"Approved memory {item['id']} ({kind})", "date": item["updated"][:10], "url": None, "kind": "approved_memory", "limitation": f"Stored with provenance: {item['provenance'][:200]}. Past context, which may be outdated."})
        if kind == "decision_record":
            result.findings.append(finding("assumption", f"Past decision ({p['decided_on']}, {p.get('status', 'active')}): {p['decision']}. A past decision is context, not a current fact; re-check it if circumstances changed.", [ref]))
        elif kind == "goal":
            result.findings.append(finding("assumption", f"Approved goal ({p['approved_on']}): {p['statement']}.", [ref]))
        elif kind == "priority":
            result.assumptions.append(f"Stored priority #{p['rank']}: {p['name']} (from approved memory {item['id']})")
        elif kind == "constraint":
            stored_constraints.append(item)
            result.assumptions.append(f"Stored constraint: {p['name']} {p['op']} {p['value']}{(' ' + p['unit']) if p.get('unit') else ''} (memory {item['id']})")
        elif kind == "strategic_preference":
            if "depth" in p and "depth" not in context:
                context["depth"] = p["depth"]
        elif kind == "decision_matrix":
            if "decision" not in context:
                context["decision"] = p["matrix"]
                result.findings.append(finding("assumption", f"Using approved decision matrix '{p['title']}' saved {item['updated'][:10]}; its scores may be outdated.", [ref]))
        elif kind == "validation_result":
            result.findings.append(finding("partial" if p["result"] == "supported" else "contradicted" if p["result"] == "refuted" else "unverified", f"Past validation ({p['date']}): '{p['hypothesis']}' was {p['result']}.", [ref]))
        elif kind == "assumption_record":
            result.assumptions.append(f"{p['statement']} (stored status: {p['status']})")
            if p["status"] == "invalidated":
                result.findings.append(finding("contradicted", f"A stored assumption was previously invalidated: {p['statement']}.", [ref]))
        elif kind == "milestone":
            result.findings.append(finding("assumption", f"Stored milestone '{p['name']}': {p['status']}" + (f", due {p['due']}." if p.get("due") else "."), [ref]))
        elif kind == "lesson_learned":
            result.findings.append(finding("analysis", f"Lesson learned ({p['date']}): {p['lesson']}", [ref]))
    current = []
    for key in ("decision", "constraint_check"):
        if isinstance(context.get(key), dict):
            current += [c for c in context[key].get("constraints", []) if isinstance(c, dict)]
    for text in constraint_conflicts(stored_constraints, current):
        result.findings.append(finding("issue", text, ["task-input"]))
        result.suggested_next_steps.append(step("clarification_question", "Your stored constraints differ from this request. Should the stored constraint be updated?"))
    return replace(req, context=context)


def can_use_model(req: TaskRequest, ctx: ExecutionContext, gateway: Any) -> tuple[bool, str]:
    if gateway is None:
        return False, "no gateway was supplied"
    if "model_use" not in ctx.permissions:
        return False, "the host did not grant model_use"
    if {"offline", "no_model"} & set(req.constraints):
        return False, "the task constraints exclude model use"
    if req.max_model_calls <= 0 or req.max_output_tokens <= 0:
        return False, "the task budget allows no model calls"
    return True, ""


async def run_steps(req: TaskRequest, ctx: ExecutionContext, result: AgentResult, p: Plan, state: dict, flags: dict) -> None:
    for name, inputs in p.steps:  # explicit steps: every grant is checked before any runs
        permitted(name, req, ctx)
        check_schema(inputs, REGISTRY[name].inputs)
    for name, inputs in p.steps:
        await call_tool(name, inputs, ctx, result, state)
    for name, inputs in p.auto:
        try:
            permitted(name, req, ctx)
        except TaskError as exc:
            flags["skipped"] = True
            result.limitations.append(f"Skipped {name}: {exc}")
            continue
        try:
            await call_tool(name, inputs, ctx, result, state)
        except TaskError as exc:
            flags.setdefault("step_errors", []).append(exc)
            result.errors.append({"code": exc.code, "message": f"{name}: {exc}"})
            result.limitations.append(f"{name} could not complete: {exc}")


def add_methods(result: AgentResult, state: dict) -> None:
    ids = [i for name in state for i in knowledge.TOOL_NOTES.get(name, [])]
    notes = knowledge.by_id(ids)[:6]
    if not notes:
        return
    for n in notes:
        if not any(s["id"] == f"kb-{n['id']}" for s in result.sources):
            result.sources.append(knowledge.source(n))
    result.findings.append(finding("analysis", "Methods applied: " + "; ".join(f"{n['title']} ({n['source']['author'].split(',')[0]} {n['source']['year']})" for n in notes) + ".", [f"kb-{n['id']}" for n in notes]))


def _last(state: dict, name: str) -> tuple[dict, Any] | None:
    return state[name][-1] if state.get(name) else None


def synthesise(req: TaskRequest, p: Plan, state: dict, result: AgentResult, flags: dict) -> str:
    """Build the recommendation (only when justified), conditions for change and the summary."""
    lead: str | None = None
    changes: list[str] = []
    m = _last(state, "weighted_decision_matrix")
    if m and m[1]:
        inputs, meta = m
        names = meta["names"]
        illustrative = inputs.get("weights_basis") == "illustrative"
        sens = _last(state, "sensitivity_analyzer")
        if sens and sens[1] and sens[1].get("intervals"):
            cnames = {c["id"]: c["name"] for c in inputs["criteria"]}
            for k, iv in sens[1]["intervals"].items():
                if iv["above"] and iv["above"] != meta["leader"]:
                    changes.append(f"{names[iv['above']]} becomes preferable if the weight of '{cnames[k]}' rises above {pct(iv['high'])}")
                if iv["below"] and iv["below"] != meta["leader"]:
                    changes.append(f"{names[iv['below']]} becomes preferable if the weight of '{cnames[k]}' falls below {pct(iv['low'])}")
        if meta["leader"] is None:
            lead = "No option satisfies every hard constraint, so NEXUS makes no recommendation. Relax a constraint or add options."
        elif meta["tie"]:
            lead = f"No recommendation: {names[meta['leader']]} and the runner-up tie; a tie-breaking criterion or better data is needed."
        else:
            margin = meta.get("margin")
            base = f"{names[meta['leader']]} is the best feasible option on the stated criteria (score {fmt(meta['scores'][meta['leader']], 4)}" + (f", margin {fmt(margin, 4)})" if margin is not None else ")")
            if meta.get("top_infeasible"):
                base += f"; {names[meta['top_infeasible']]} scored higher but violates a hard constraint"
            lead = ("Provisional (illustrative weights, not your priorities): " if illustrative else "Recommended: ") + base + "."
            flags["recommended"] = not illustrative
    sc = _last(state, "scenario_comparator")
    if sc and sc[1]:
        names = {a["id"]: a["name"] for a in sc[0]["alternatives"]}
        picks = {k: v for k, v in sc[1]["picks"].items() if v}
        if sc[1]["robust"] and picks:
            text = f"{names[next(iter(picks.values()))]} is preferred under every decision rule applied to the scenarios."
        else:
            text = "Across the scenarios the preferred option depends on attitude to downside risk: " + ", ".join(f"{k.replace('_', ' ')} → {names[v]}" for k, v in picks.items()) + "."
            changes.append("the choice between options changes with how much weight you put on the worst case")
        lead = f"{lead} {text}" if lead else text
    for name in ("sensitivity_analyzer",):
        s = _last(state, name)
        if s and s[1] and s[1].get("leader") and not lead and s[0].get("operation") in {"one_variable", "tornado"}:
            lead = f"At the base values, {s[1]['leader']} is preferred."
        if s and s[1] and s[1].get("breakpoints"):
            for root, a, b, _ in s[1]["breakpoints"][:3]:
                changes.append(f"{b} overtakes {a} when {s[0]['variable']} crosses {fmt(root)}")
        if s and s[1] and s[1].get("flipping"):
            changes.append(f"within their stated ranges, {', '.join(s[1]['flipping'])} can change the preferred option")
    alloc = _last(state, "resource_allocation_analyzer")
    if alloc and alloc[1] and alloc[1].get("selected") is not None:
        names = {o["id"]: o["name"] for o in alloc[0]["options"]}
        text = f"Best allocation within the limits: {', '.join(names[i] for i in alloc[1]['selected']) or 'none of the options'}."
        lead = f"{lead} {text}" if lead else text
    da = _last(state, "devils_advocate")
    if da and da[1]:
        verdict = da[1]["verdict"].replace("_", " ")
        lead = f"{lead} Proposal verdict: {verdict}." if lead else f"Proposal verdict: {verdict}."
    fp = _last(state, "first_principles_analyzer")
    fallback = None
    if fp and fp[1] and fp[1].get("proposed") and not lead:
        lead = f"The proposed solution ('{fp[1]['proposed']}') is not yet justified: the limiting factor has not been measured. Measure first, then choose the remedy that matches the evidence."
    elif fp and fp[1] and fp[1].get("candidates"):
        fallback = f"The limiting factor is not established yet. Candidates to check: {', '.join(fp[1]['candidates'][:5])}. Smallest useful experiment: {fp[1]['experiment']}"
    arg = _last(state, "argument_analyzer")
    if arg and arg[1] and arg[1]["issues"] and not lead:
        kinds = list(dict.fromkeys(i["type"].replace("_", " ") for i in arg[1]["issues"]))
        lead = f"Reasoning check: {len(arg[1]['issues'])} issue(s) to resolve before acting ({', '.join(kinds[:4])})."
    cons = _last(state, "consequence_analyzer")
    if cons and cons[1] and cons[1]["patterns"] and not fallback:
        fallback = f"Second-order effects to weigh ({', '.join(cons[1]['patterns'])}) are listed with controls; they are plausible effects to check, not forecasts."
    rv = _last(state, "specialist_report_reviewer")
    cmp_ = _last(state, "cross_agent_report_comparator")
    if rv and rv[1]:
        verdicts = ", ".join(f"{ref.split(':')[0].upper()}: {v.replace('_', ' ').lower()}" for ref, v in rv[1]["verdicts"].items())
        lead = f"Reviewed {len(rv[1]['verdicts'])} specialist report(s) — {verdicts}."
    if cmp_ and cmp_[1]:
        n = len(cmp_[1]["conflicts"]) + len(cmp_[1]["structured"])
        extra = f" {n} disagreement(s) identified and preserved for the user." if n else " No direct disagreement detected."
        if cmp_[1]["echo"]:
            extra += f" {cmp_[1]['echo']} claim(s) rest only on agreement without independent evidence."
        lead = (lead or "Compared the specialist positions.") + extra
    asm = _last(state, "assumption_tracker")
    if asm and asm[1]:
        for aid in asm[1]["fragile"][:2]:
            changes.append(f"assumption {aid} proves false")
        if asm[1]["hidden"]:
            hidden = f"The request rests on {len(asm[1]['hidden'])} unstated assumption(s) that need evidence before acting (first: {asm[1]['hidden'][0][1].rstrip('.')})."
            lead = f"{lead} {hidden}" if lead and arg and lead.startswith("Reasoning check") else lead or hidden
    lead = lead or fallback
    if lead:
        body = lead
        if changes:
            body += " Conditions that would change this: " + "; ".join(dict.fromkeys(changes)) + "."
        fragile_n = len(asm[1]["fragile"]) if asm and asm[1] else 0
        if fragile_n:
            body += f" Remaining uncertainty: {fragile_n} fragile assumption(s) — see validation experiments."
        label = "recommendation" if (flags.get("recommended") or rv or cmp_ or da or (fp and fp[1] and fp[1].get("proposed"))) else "analysis"
        result.findings.append(finding(label, body, ["nexus-method", "task-input"]))
        return body[:1000]
    first = next((f["text"] for f in result.findings if not f["text"].startswith((LABEL["supported"], LABEL["analysis"] + " Methods"))), result.findings[0]["text"] if result.findings else "")
    return first.split("] ", 1)[-1][:1000]


def finalize(result: AgentResult, req: TaskRequest, flags: dict) -> None:
    cited = {s for f in result.findings for s in f["source_ids"]} | {s for c in result.calculations for s in c["source_ids"]}
    known = {s["id"] for s in result.sources}
    for s in (METHOD, TASK_INPUT, PATTERN):
        if s["id"] in cited and s["id"] not in known:
            result.sources.insert(0, dict(s))
    for key, n in LIMITS.items():
        items = getattr(result, key)
        if len(items) > n:
            del items[n:]
            if key != "limitations":
                result.limitations.append(f"Output trimmed: only the first {n} {key} are included.")
    result.limitations[:] = result.limitations[: LIMITS["limitations"]]
    if result.findings or result.calculations:
        known = {s["id"] for s in result.sources}
        missing = sorted(cited - known)
        if len(result.verification) < LIMITS["verification"]:
            result.verification.append(check("source_integrity", "qualified" if missing else "passed", f"Cited sources not included: {', '.join(missing[:5])}." if missing else "Every cited source ID resolves to a listed source."))
    result.suggested_next_steps[:] = cap(result.suggested_next_steps, req.constraints)
    result.suggested_next_steps.sort(key=lambda s: STEP_ORDER.index(s["type"]))
    del result.suggested_next_steps[60:]


def decide(result: AgentResult, flags: dict) -> None:
    if flags.get("execution"):
        result.status = Status.BLOCKED
        result.requires_confirmation = True
        result.suggested_next_steps.insert(0, step("action_proposal", "The request asks for a real-world action. NEXUS only analyses; JARVIS must obtain the user's explicit approval and use an authorised execution path."))
        result.errors.append({"code": "execution_not_permitted", "message": "NEXUS does not execute, purchase, deploy, delete, send or change anything."})
        result.summary = ("Blocked: NEXUS does not perform actions. Analysis returned for the user to decide. " + result.summary)[:1000]
        return
    own_failed = [v for v in result.verification if v["status"] == "failed" and not v["check"].startswith("subject:")]
    if own_failed or flags.get("skipped") or flags.get("model_unavailable") or flags.get("step_errors"):
        result.status = Status.PARTIAL
    elif not result.findings and not result.calculations:
        result.status = Status.NEEDS_CLARIFICATION
    else:
        result.status = Status.COMPLETED


async def analyze(req: TaskRequest, ctx: ExecutionContext, gateway: Any, result: AgentResult, flags: dict) -> None:
    text = f"{req.objective}\n{req.query}"
    if sensitive([req.query, req.objective, req.context, req.constraints]):
        raise TaskError("sensitive_input", "Remove credentials, card numbers or account identifiers before analysis.", Status.BLOCKED)
    if harmful(text):
        raise TaskError("harmful_request", "Declined: NEXUS does not develop strategies for coercion, deception, fraud, exploitation or unauthorised access. It can analyse lawful alternatives.", Status.BLOCKED)
    flags["execution"] = outside_authority(text)
    rnd = req.context.get("review_round", 1)
    if type(rnd) is not int or rnd < 1:
        raise TaskError("context_fields", "context.review_round must be a positive integer.")
    if rnd > ctx.max_review_rounds and req.context.get("new_evidence") is not True:
        result.findings.append(finding("analysis", f"Review round {rnd} exceeds the bounded limit of {ctx.max_review_rounds} and no new evidence was supplied. Another review of the same material is unlikely to change the decision; proceed to final synthesis or supply new evidence or a different validation method.", ["task-input"]))
        result.verification.append(check("review_bound", "passed", f"Stopped at round {rnd} (limit {ctx.max_review_rounds}); no model calls made."))
        flags["stopped"] = True
        result.summary = "Review stopped: bounded review limit reached without new evidence."
        return
    req = apply_memory(req, ctx, result)
    p = plan(req)
    flags["plan"] = p
    usable, why_not = can_use_model(req, ctx, gateway)
    if p.mode is None:
        if usable and p.use_model:
            try:
                p.mode = await classify(req, ctx, gateway, result.usage, [m for m in MODES if m != "deep"])
            except TaskError as exc:
                result.errors.append({"code": exc.code, "message": str(exc)})
            if p.mode:
                p = plan(replace(req, context={**req.context, "mode": p.mode}))
                flags["plan"] = p
        if p.mode is None and flags["execution"]:
            result.findings.append(finding("analysis", "The request asks NEXUS to carry out an action rather than analyse a decision. NEXUS has no execution capability; if you want the decision analysed (for example whether the purchase is justified), ask for that.", ["task-input"]))
            return
        if p.mode is None:
            result.suggested_next_steps.extend(suggest(text, req.objective, set()))
            raise TaskError("out_of_scope", "This request does not ask for a decision, strategy, risk or reasoning analysis. JARVIS should route it to another specialist or answer it directly.")
    if p.ignored:
        result.limitations.append(f"Ignored unrecognised context keys: {', '.join(p.ignored[:10])}.")
    result.verification.append(check("mode_selection", "passed", f"Mode: {p.mode} ({p.reason}); depth: {p.depth}."))
    state: dict = {}
    await run_steps(req, ctx, result, p, state, flags)
    if p.options and p.free_text:
        result.findings.insert(0, finding("analysis", f"Options identified in the request: {'; '.join(p.options)}. No criteria, scores or evidence were supplied to compare them.", ["task-input"]))
        result.suggested_next_steps.append(step("clarification_question", "Which criteria matter most for this choice, and what do you know about each option against them?"))
    wanted = p.extract or p.critique
    if wanted and not usable:
        flags["model_unavailable"] = True
        result.limitations.append(f"Model assistance was requested but skipped: {why_not}. Output is deterministic only.")
    elif wanted:
        try:
            if p.extract:
                out, structured = await extract(req, ctx, gateway, result.usage, p.depth)
                merge(result, out)
                flags["model_used"] = True
                if structured["assumptions"] and "assumption_tracker" in req.allowed_tools and "assumption_tracker" in ctx.allowed_tools:
                    await call_tool("assumption_tracker", {"assumptions": structured["assumptions"], "text": text[:20000]}, ctx, result, state)
            if p.critique:
                preliminary = synthesise(req, p, dict(state), AgentResult("probe"), dict(flags)) or (result.findings[0]["text"] if result.findings else req.objective)
                out, verdict = await critique(req, ctx, gateway, result.usage, preliminary, result.findings, result.assumptions)
                merge(result, out)
                flags["model_used"] = True
                if verdict in {"not_defensible", "insufficient_information"}:
                    result.limitations.append(f"The model critique judged the preliminary conclusion '{verdict.replace('_', ' ')}'. This opinion is unverified but warrants checking the flagged points before acting.")
        except TaskError as exc:
            flags["model_unavailable"] = True
            result.errors.append({"code": exc.code, "message": str(exc)})
            result.limitations.append(f"Model step stopped ({exc}) after {result.usage['model_calls']} of {req.max_model_calls} permitted call(s). Deterministic findings are unaffected.")
    if p.depth != "quick":
        add_methods(result, state)
    flags["summary"] = synthesise(req, p, state, result, flags)
    if result.calculations:
        result.verification.append(check("deterministic_calculations", "passed", f"All {len(result.calculations)} calculation(s) were computed by deterministic tools from the supplied inputs; none came from a model."))
    result.verification.append(check("model_budget", "passed", f"{result.usage['model_calls']} of {req.max_model_calls} permitted model call(s) used."))
    present = {s["agent_id"] for s in result.suggested_next_steps if s["type"] == "delegation_suggestion"}
    if p.mode in {"deep", "standard", "resources", "scenarios"} and p.free_text:
        result.suggested_next_steps.extend(suggest(text, req.objective, present))
    errors = flags.get("step_errors", [])
    if errors and not result.findings and not result.calculations:
        raise errors[0]


async def run_bounded(req: TaskRequest, ctx: ExecutionContext, gateway: Any, result: AgentResult, flags: dict) -> None:
    if ctx.cancel is not None and ctx.cancel.is_set():
        raise asyncio.CancelledError
    loop = asyncio.get_running_loop()
    expires = loop.time() + req.deadline_seconds
    work = asyncio.create_task(analyze(req, ctx, gateway, result, flags))
    stop = asyncio.create_task(ctx.cancel.wait()) if ctx.cancel is not None else None
    tasks = {work, stop} if stop else {work}
    try:
        ready, _ = await asyncio.wait(tasks, timeout=req.deadline_seconds, return_when=asyncio.FIRST_COMPLETED)
        if stop in ready:
            raise asyncio.CancelledError
        if work not in ready or loop.time() >= expires:
            raise TimeoutError
        await work
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def execute_task(request: Any, context: Any, gateway: Any = None) -> AgentResult:
    start = time.monotonic()
    task_id = request.get("task_id") if isinstance(request, dict) else getattr(request, "task_id", None)
    result = AgentResult(task_id if valid_id(task_id) else "invalid-request")
    flags: dict = {}
    req: TaskRequest | None = None
    try:
        req = TaskRequest.parse(request)
        ctx = ExecutionContext.adopt(context)
        await run_bounded(req, ctx, gateway, result, flags)
        if not flags.get("stopped"):
            result.summary = flags.get("summary", "")
        decide(result, flags)
    except asyncio.CancelledError:
        result.status, result.summary = Status.CANCELLED, "Task cancelled."
        result.errors.append({"code": "cancelled", "message": result.summary})
    except TimeoutError:
        result.status, result.summary = Status.CANCELLED, "Task deadline expired."
        result.errors.append({"code": "deadline", "message": result.summary})
    except TaskError as exc:
        if exc.status in {Status.BLOCKED, Status.NEEDS_CLARIFICATION, Status.FAILED}:
            result.status = exc.status
        else:
            result.status = Status.PARTIAL if result.findings or result.calculations else exc.status
        result.summary = str(exc)
        result.errors.append({"code": exc.code, "message": str(exc)})
        result.limitations.append(str(exc))
    except Exception:
        result.status = Status.PARTIAL if result.findings or result.calculations else Status.FAILED
        result.summary = "Analysis stopped after an unexpected execution error."
        result.errors.append({"code": "execution_error", "message": result.summary})
    if req is not None:
        finalize(result, req, flags)
    result.usage["elapsed_ms"] = round((time.monotonic() - start) * 1000, 3)
    return result
