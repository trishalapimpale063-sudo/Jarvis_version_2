"""Optional model assistance with deterministic vetting.

Three bounded uses: (1) mode classification when the lexical router finds nothing,
(2) extraction of a structured problem from free text, (3) a deep-mode critique of the
deterministic preliminary conclusion. Model output is never treated as evidence: claims it
labels user-supplied are checked against the user's text, numbers absent from the input
are flagged, and everything else is published as a labelled hypothesis. Model output never
changes a deterministic calculation or overrides a deterministic verdict.
"""

import json
import re
from functools import lru_cache
from importlib.resources import files
from typing import Any

from .contracts import LEVEL, NOTE, STR, arr, bundle, check, enum, finding, obj, step
from .gateway import choose_model, structured_call
from .safety import scrub
from .text import clip, content, overlap

MODEL_SOURCE = {
    "id": "model-analysis",
    "name": "Language-model structuring of the request (via the injected gateway)",
    "date": None,
    "url": None,
    "kind": "model_hypothesis",
    "limitation": "Model output is unverified. NEXUS used it only to structure the problem and to suggest hypotheses; no model figure entered a calculation.",
}
NULLABLE_NOTE = {"type": ["string", "null"], "maxLength": 2000}
EXTRACT = obj(
    {
        "objective": NOTE,
        "proposed_solution": NULLABLE_NOTE,
        "alternatives": arr(STR, 8, 0),
        "claims": arr(obj({"text": NOTE, "basis": enum("user_supplied", "hypothesis")}), 20, 0),
        "assumptions": arr(obj({"statement": NOTE, "impact_if_wrong": LEVEL}), 12, 0),
        "constraints": arr(NOTE, 12, 0),
        "missing_information": arr(NOTE, 10, 0),
        "risks": arr(NOTE, 10, 0),
    },
    ["objective", "alternatives", "claims", "assumptions", "constraints", "missing_information", "risks"],
)
CRITIQUE = obj(
    {
        "counterarguments": arr(obj({"text": NOTE, "grounded_in": arr(STR, 6, 0)}), 8, 0),
        "failure_conditions": arr(NOTE, 8, 0),
        "alternative_explanations": arr(NOTE, 6, 0),
        "verdict": enum("defensible", "defensible_with_conditions", "not_defensible", "insufficient_information"),
    }
)
CLASSIFY = obj({"mode": {"type": "string", "maxLength": 40}})
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


@lru_cache(maxsize=1)
def system_prompt() -> str:
    return files("nexus").joinpath("prompts/system.md").read_text(encoding="utf8")


def _messages(payload: dict) -> list[dict]:
    raw = json.dumps(payload, ensure_ascii=False)
    return [{"role": "system", "content": system_prompt()}, {"role": "user", "content": raw[:24000]}]


async def classify(req: Any, ctx: Any, gateway: Any, usage: dict, modes: list[str]) -> str | None:
    payload = {"task": "classify_mode", "text": scrub(f"{req.objective}\n{req.query}")[:4000], "modes_available": [*modes, "out_of_scope"]}
    data = await structured_call(gateway, _messages(payload), {**CLASSIFY, "properties": {"mode": {"enum": [*modes, "out_of_scope"]}}}, "classify_mode", req, ctx, usage, model=ctx.model)
    return None if data["mode"] == "out_of_scope" else data["mode"]


def _figures_ok(text: str, source: str) -> bool:
    return all(n in source for n in NUMBER.findall(text))


async def extract(req: Any, ctx: Any, gateway: Any, usage: dict, depth: str) -> tuple[dict, dict]:
    """Return (bundle, structured problem). Raises TaskError on budget or schema failure."""
    user_text = f"{req.objective}\n{req.query}"
    model, note = choose_model(depth, ctx)
    payload = {"task": "extract_problem", "objective": scrub(req.objective)[:2000], "text": scrub(req.query)[:6000], "constraints": req.constraints[:20]}
    data = await structured_call(gateway, _messages(payload), EXTRACT, "extract_problem", req, ctx, usage, model=model, repairs=1 if depth == "deep" else 0)
    out = bundle([MODEL_SOURCE])
    src = ["model-analysis"]
    user_tokens = content(user_text)
    downgraded = 0
    for c in data["claims"]:
        verbatim = c["basis"] == "user_supplied" and overlap(content(c["text"]), user_tokens) >= 0.8 and len(content(c["text"]) - user_tokens) <= 2
        if c["basis"] == "user_supplied" and not verbatim:
            downgraded += 1
        if verbatim:
            out["findings"].append(finding("assumption", f"User-stated: {clip(c['text'], 300)}", ["task-input"]))
        else:
            flag = "" if _figures_ok(c["text"], user_text) else " (contains a figure not present in your input; unverified)"
            out["findings"].append(finding("hypothesis", f"Model-suggested claim: {clip(c['text'], 300)}{flag}", src))
    if data.get("proposed_solution"):
        out["findings"].append(finding("analysis", f"Proposed solution identified (model-structured): {clip(data['proposed_solution'], 200)}. It is evaluated against the objective, not assumed correct.", src))
    for a in data["alternatives"]:
        flag = "" if _figures_ok(a, user_text) else " (figure not in your input)"
        out["findings"].append(finding("hypothesis", f"Candidate alternative (model-suggested, unevaluated): {clip(a, 200)}{flag}", src))
    for m in data["missing_information"][:5]:
        out["next_steps"].append(step("clarification_question", clip(m, 300)))
    for r in data["risks"]:
        out["risks"].append(f"{clip(r, 300)} (model-identified, unverified)")
    out["verification"].append(
        check("model_output_vetted", "qualified" if downgraded else "passed", f"Model output labelled as hypotheses; {downgraded} claim(s) it called user-supplied did not match your text and were downgraded. {note}")
    )
    structured = {
        "objective": data["objective"],
        "proposed_solution": data.get("proposed_solution"),
        "alternatives": data["alternatives"],
        "assumptions": [{"id": f"m{i + 1}", "statement": a["statement"], "impact_if_wrong": a["impact_if_wrong"]} for i, a in enumerate(data["assumptions"])],
    }
    return out, structured


async def critique(req: Any, ctx: Any, gateway: Any, usage: dict, preliminary: str, findings: list[dict], assumptions: list[str]) -> tuple[dict, str]:
    model, note = choose_model("deep", ctx)
    items = [{"id": f"F{i + 1}", "text": scrub(f["text"])[:400]} for i, f in enumerate(findings[:25])]
    payload = {"task": "critique", "preliminary_conclusion": scrub(preliminary)[:1500], "findings": items, "assumptions": [scrub(a)[:300] for a in assumptions[:15]]}
    data = await structured_call(gateway, _messages(payload), CRITIQUE, "critique", req, ctx, usage, model=model, repairs=1)
    ids = {i["id"] for i in items}
    out = bundle([MODEL_SOURCE])
    for c in data["counterarguments"]:
        grounded = [g for g in c["grounded_in"] if g in ids]
        tag = f" (grounded in {', '.join(grounded)})" if grounded else " (general; not tied to a specific finding)"
        out["findings"].append(finding("hypothesis", f"Model critique: {clip(c['text'], 300)}{tag}", ["model-analysis"]))
    for f in data["failure_conditions"][:4]:
        out["findings"].append(finding("hypothesis", f"Model-suggested failure condition: {clip(f, 240)}", ["model-analysis"]))
    for e in data["alternative_explanations"][:3]:
        out["findings"].append(finding("hypothesis", f"Model-suggested alternative explanation: {clip(e, 240)}", ["model-analysis"]))
    out["verification"].append(check("model_critique_vetted", "passed", f"Critique published as hypotheses only; it did not change any calculation or verdict. {note}"))
    return out, data["verdict"]
