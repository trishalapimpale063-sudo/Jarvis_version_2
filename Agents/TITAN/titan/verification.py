"""Business decision verification.

Three layers:
1. merge(): every tool bundle must match its schema, reference only known sources and
   contain finite calculations before it enters the result.
2. vet_model_output(): model claims are re-labelled from their declared basis and the
   evidence actually available. Untraceable figures, guarantee language, deceptive
   advice and recommendations that contradict the evidence verdict are removed.
3. final_checks(): cross-cutting checks over the assembled result (optimistic growth or
   conversion assumptions, unsupported revenue projections, guarantee language, and an
   evidence-status tally mapped onto the shared verification schema).
"""

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .safety import deceptive, guarantee_language
from .schemas import AgentResult, Status, TaskError
from .tools.common import (
    ASSUMPTION,
    CONTRADICTED,
    EVIDENCE_STATUSES,
    HYPOTHESIS,
    PARTIAL,
    RECOMMENDATION,
    SUPPORTED,
    UNVERIFIED,
    check,
    finding,
)
from .tools.contracts import BUNDLE, SPECIALISTS, arr, check_schema, enum, obj

SHORT = {"type": "string", "minLength": 1, "maxLength": 600}
TOPICS = (
    "customer",
    "problem",
    "alternatives",
    "competition",
    "market",
    "demand",
    "pricing",
    "business_model",
    "product",
    "marketing",
    "operations",
    "regulation",
    "technology",
    "finance",
    "strategy",
)
MODEL_SCHEMA = obj(
    {
        "claims": arr(
            obj(
                {
                    "text": SHORT,
                    "basis": enum("verified_fact", "user_supplied", "research_estimate", "hypothesis"),
                    "source_ids": arr({"type": "string", "maxLength": 64}, 8, 0),
                    "topic": enum(*TOPICS),
                }
            ),
            25,
            0,
        ),
        "recommendations": arr(obj({"text": SHORT, "rationale": SHORT}), 10, 0),
        "risks": arr({"type": "string", "minLength": 1, "maxLength": 400}, 10, 0),
        "assumptions": arr({"type": "string", "minLength": 1, "maxLength": 400}, 10, 0),
        "questions": arr({"type": "string", "minLength": 1, "maxLength": 300}, 6, 0),
        "validation_experiments": arr(
            obj(
                {
                    "hypothesis": SHORT,
                    "method": enum("interviews", "survey", "landing_page", "prototype", "demo", "usability_test", "preorder", "concierge", "desk_research"),
                    "success_signal": SHORT,
                }
            ),
            8,
            0,
        ),
        "delegations": arr(obj({"agent_id": enum(*[s for s in SPECIALISTS if s != "titan"]), "objective": SHORT}), 4, 0),
    }
)
FIGURE = re.compile(
    r"(?<![\w.])(?:[$₹€£]\s?)?(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(\d+))?\s?(%|percent|x\b|k\b|m\b|bn\b|million|billion|crore|lakh|thousand)?",
    re.I,
)
SCALE_UP = re.compile(r"\b(?:scale|raise (?:funding|capital|money)|hire|quit (?:your|my) job|invest heavily|expand nationally|go all[- ]in|launch nationally|mass[- ]market)\b", re.I)
GROWTH_CLAIM = re.compile(r"(\d+(?:\.\d+)?)\s?%\s*(?:month[- ]over[- ]month|mom|per month|monthly|a month)", re.I)


def merge(result: AgentResult, bundle: dict) -> None:
    check_schema(bundle, BUNDLE, output=True)
    sources = {s["id"]: s for s in result.sources}
    for source in bundle.get("sources", []):
        if source["id"] in sources and sources[source["id"]] != source:
            if source["id"] in {"task-input", "titan-method", "titan-hypothesis"}:
                continue
            raise TaskError("source_collision", "A source ID has conflicting metadata.", Status.FAILED)
        sources[source["id"]] = source
    for row in [*bundle.get("findings", []), *bundle.get("calculations", [])]:
        if not set(row["source_ids"]).issubset(sources):
            raise TaskError("unsupported_claim", "A finding references missing evidence.", Status.FAILED)
    for row in bundle.get("calculations", []):
        try:
            if not Decimal(row["value"]).is_finite():
                raise InvalidOperation
        except InvalidOperation as exc:
            raise TaskError("invalid_calculation", "A calculation returned an invalid value.", Status.FAILED) from exc
    if bundle.get("calculations"):
        result.verification.append(
            check("calculation_contract", "passed", "Finite decimal results include units, formula, input values and provenance.")
        )
    result.sources = list(sources.values())
    for key in ("calculations", "findings", "verification"):
        getattr(result, key).extend(bundle.get(key, []))
    for key in ("risks", "limitations", "assumptions"):
        existing = getattr(result, key)
        existing.extend(x for x in bundle.get(key, []) if x not in existing)
    seen = {json.dumps(s, sort_keys=True) for s in result.suggested_next_steps}
    for s in bundle.get("next_steps", []):
        key = json.dumps(s, sort_keys=True)
        if key not in seen:
            seen.add(key)
            result.suggested_next_steps.append(s)


def normalise_figure(match: re.Match) -> str:
    whole = match.group(1).replace(",", "")
    frac = (match.group(2) or "").rstrip("0")
    return whole.lstrip("0") + ("." + frac if frac else "") or "0"


def figures(text: str) -> set[str]:
    """Material numbers in text: percentages, scaled amounts and integers above ten (years excluded)."""
    found = set()
    for m in FIGURE.finditer(text):
        value = normalise_figure(m)
        unit = (m.group(3) or "").lower()
        try:
            number = Decimal(value)
        except InvalidOperation:
            continue
        if not unit and (number <= 10 or (1900 <= number <= 2100 and "," not in m.group(1) and "." not in value)):
            continue
        found.add(value)
    return found


def traceable_numbers(*texts: str) -> set[str]:
    numbers = set()
    for t in texts:
        for m in FIGURE.finditer(t):
            numbers.add(normalise_figure(m))
    return numbers


def vet_model_output(data: dict, evidence: dict[str, str], user_text: str, calc_values: list[str], verdict: str | None) -> dict:
    """Turn a schema-valid model payload into a labelled, checked bundle.

    evidence maps usable source IDs to their text (excerpt plus figures).
    """
    out: dict[str, Any] = {"findings": [], "sources": [dict(HYPOTHESIS)], "verification": [], "risks": [], "assumptions": [], "limitations": [], "next_steps": []}
    allowed_user = traceable_numbers(user_text, *calc_values)
    removed = 0
    for claim in data["claims"]:
        text, basis = claim["text"].strip(), claim["basis"]
        cited = [s for s in claim["source_ids"] if s in evidence]
        bogus = [s for s in claim["source_ids"] if s not in evidence and s != "task-input"]
        nums = figures(text)
        if guarantee_language(text):
            out["verification"].append(check("guarantee_language", "failed", "Removed a model claim that promised an outcome."))
            removed += 1
            continue
        if bogus:
            out["verification"].append(check("missing_source", "failed", f"A model claim cited source IDs that were not supplied ({', '.join(bogus[:3])}). Citation removed."))
        if basis in {"verified_fact", "research_estimate"}:
            if not cited:
                if nums:
                    out["verification"].append(check("invented_figure", "failed", f"Removed an uncited model claim containing figures ({', '.join(sorted(nums)[:3])})."))
                    removed += 1
                    continue
                out["verification"].append(check("missing_source", "failed", "A model claim presented as fact had no supporting source. Downgraded to unverified."))
                out["findings"].append(finding(text, UNVERIFIED, ["titan-hypothesis"]))
                continue
            support = traceable_numbers(*(evidence[s] for s in cited))
            if nums - support:
                out["verification"].append(check("untraceable_figure", "failed", f"Removed a claim whose figures ({', '.join(sorted(nums - support)[:3])}) do not appear in the cited sources."))
                removed += 1
                continue
            out["findings"].append(finding(text + " (model summary of cited evidence; not independently verified)", PARTIAL, cited))
        elif basis == "user_supplied":
            if nums - allowed_user:
                out["verification"].append(check("untraceable_figure", "failed", f"Removed a claim attributed to the user with figures the user did not supply ({', '.join(sorted(nums - allowed_user)[:3])})."))
                removed += 1
                continue
            out["findings"].append(finding(text, ASSUMPTION, ["task-input"]))
        else:
            if nums - allowed_user:
                out["verification"].append(check("invented_figure", "failed", f"Removed a model hypothesis containing invented figures ({', '.join(sorted(nums - allowed_user)[:3])})."))
                removed += 1
                continue
            out["findings"].append(finding(text, UNVERIFIED, ["titan-hypothesis"]))
    for rec in data["recommendations"]:
        text = f"{rec['text'].strip()} Rationale: {rec['rationale'].strip()}"
        if guarantee_language(text) or deceptive(text):
            out["verification"].append(check("unsafe_recommendation", "failed", "Removed a recommendation that promised outcomes or suggested a deceptive practice."))
            removed += 1
            continue
        if verdict in {"insufficient_information", "unvalidated", "weak"} and SCALE_UP.search(rec["text"]):
            out["verification"].append(check("contradictory_recommendation", "failed", "Removed a recommendation to scale or commit heavily, which contradicts the unvalidated evidence verdict."))
            removed += 1
            continue
        if figures(text) - allowed_user - traceable_numbers(*evidence.values()):
            out["verification"].append(check("invented_figure", "failed", "Removed a recommendation containing figures not found in inputs or evidence."))
            removed += 1
            continue
        out["findings"].append(finding(text, RECOMMENDATION, ["titan-hypothesis"]))
    for key in ("risks", "assumptions"):
        for item in data[key]:
            if guarantee_language(item):
                removed += 1
                continue
            out[key].append(item if key == "risks" else f"{item} (model-proposed assumption)")
            m = GROWTH_CLAIM.search(item)
            if m and Decimal(m.group(1)) > 20:
                out["verification"].append(check("optimistic_growth", "qualified", f"Assumes {m.group(1)}% monthly growth; compounded for a year that is more than {int((1 + Decimal(m.group(1)) / 100) ** 12)}x. Justify the driver."))
    for q in data["questions"]:
        out["next_steps"].append({"type": "clarification_question", "objective": q})
    for e in data["validation_experiments"]:
        if deceptive(e["hypothesis"] + " " + e["success_signal"]):
            removed += 1
            continue
        out["next_steps"].append({"type": "validation_experiment", "objective": f"{e['method'].replace('_', ' ').title()}: test that {e['hypothesis']} Success signal: {e['success_signal']}"})
    for d in data["delegations"]:
        out["next_steps"].append({"type": "delegation_suggestion", "agent_id": d["agent_id"], "objective": d["objective"]})
    if removed:
        out["limitations"].append(f"{removed} model statement(s) were removed by verification (see verification entries).")
    out["verification"].append(check("model_output_schema", "passed", "Model output matched the structured schema and every kept claim carries an evidence label."))
    return out


def final_checks(result: AgentResult, verdict: str | None) -> None:
    for c in result.calculations:
        name, value = c["name"].rsplit("/ ", 1)[-1], Decimal(c["value"])
        if c["basis"] != "hypothetical":
            continue
        if name in {"growth_rate", "compound_growth_rate"} and ("month" in c["unit"] and value > 20 or value > 100):
            result.verification.append(check("optimistic_growth", "qualified", f"{c['name']} assumes {c['value']}{c['unit']}. Test the plan under slower growth."))
        if name == "conversion_rate" and value > 20:
            result.verification.append(check("optimistic_conversion", "qualified", f"An assumed conversion rate of {c['value']}% is high for cold traffic. Base it on measured data."))
    if verdict in {"insufficient_information", "unvalidated", "weak"} and any(c["name"].endswith("/ revenue") for c in result.calculations):
        result.verification.append(check("unsupported_projection", "qualified", "Revenue scenarios are present but demand has not been demonstrated; treat them as illustrations, not projections."))
    for f in result.findings:
        if "titan-method" not in f["source_ids"] and guarantee_language(f["text"]):
            result.verification.append(check("guarantee_language", "qualified", "A supplied statement contains outcome-guarantee language. TITAN does not endorse guarantees of success, revenue or growth."))
            break
    tally = {s: sum(f["text"].startswith(f"[{s}]") for f in result.findings) for s in EVIDENCE_STATUSES}
    status = "failed" if tally[CONTRADICTED] else "qualified" if tally[UNVERIFIED] or tally[ASSUMPTION] or tally[PARTIAL] else "passed"
    result.verification.append(
        check(
            "evidence_status",
            status,
            "Claim labels — " + ", ".join(f"{k}: {v}" for k, v in tally.items()) + ". "
            f"{SUPPORTED} = backed by checked evidence or reviewed references; {PARTIAL} = cited but not independently verified; "
            f"{ASSUMPTION} = caller-supplied or stated assumption; {UNVERIFIED} = hypothesis without evidence; {CONTRADICTED} = conflicting evidence.",
        )
    )
