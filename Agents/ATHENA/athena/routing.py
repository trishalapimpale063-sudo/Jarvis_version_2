"""Interpret common student requests conservatively. The registry owns all execution."""

import re
from . import assessment, teaching

DELEGATIONS = {
    "oracle": r"\b(latest research|current research|verify sources|literature review)\b",
    "forge": r"\b(build an app|refactor|codebase|software implementation)\b",
    "quantum": r"\b(train a model|advanced statistics|statistical modelling)\b",
    "nexus": r"\b(compare study strategies|strategic decision)\b",
    "muse": r"\b(presentation design|design a presentation)\b",
    "chronos": r"\b(remind me|calendar reminder|schedule a reminder)\b",
    "atlas": r"\b(compound interest|financial literacy)\b",
    "titan": r"\b(entrepreneurship|business model)\b",
    "sentinel": r"\b(defensive security|secure my account)\b",
}
ACTIVE = re.compile(
    r"\b(live|active|ongoing|graded)\s+(?:[a-z]+ ){0,2}(exam|test|quiz|assessment)\b|\b(?:in|taking|during) (?:my|the|a|an) (?:final |online )?(?:exam|test|quiz)\b",
    re.I,
)
CONFUSION = re.compile(
    r"confused|don't understand|didn't understand|do not understand|don't get|another way|still unclear", re.I
)


def route(req):
    context = req.context
    q = req.query.strip().rstrip("?.").strip()
    q = re.sub(r"^what is (?:the )?", "", q, flags=re.I)
    q = re.sub(r"\s+with respect to x$", "", q, flags=re.I)
    if q.lower().startswith("determinant of "):
        import json

        return "matrix", {"operation": "determinant", "rows": json.loads(q[len("determinant of ") :])}
    low = q.casefold()
    mode = context.get("mode", "mastery")
    explicit = context.get("topic")
    subject = context.get("subject")
    if mode not in (*teaching.MODES, "documents"):
        raise ValueError("Unknown teaching mode.")
    if explicit is not None and not isinstance(explicit, str):
        raise ValueError("Topic must be text.")
    if subject is not None and not isinstance(subject, str):
        raise ValueError("Subject must be text.")
    chosen = teaching.topic_for(explicit or q, subject)
    if explicit is None and req.objective != req.query and not chosen:
        chosen = teaching.topic_for(req.objective, subject)
    if mode == "documents":
        search = context.get("search", {})
        if search:
            return "document_search", search
        if re.search(r"questions?", low):
            args = {"kind": "question"}
            marks = [int(v) for v in re.findall(r"(\d+)\s*[- ]?marks?", low)]
            if marks:
                args["marks"] = list(dict.fromkeys(marks))
            boundary = re.search(r"(?:up to|through)\s+(.+)$", q, re.I)
            if boundary:
                args["through"] = boundary[1].strip()
            elif explicit:
                args["query"] = explicit
            else:
                match = re.search(r"(?:about|on)\s+(.+)$", q, re.I)
                if match:
                    args["query"] = match[1]
            return "document_search", args
        return "document_search", {"query": explicit or q}
    conversion = re.fullmatch(r"convert\s+([+-]?\d+(?:\.\d+)?)\s+(.+?)\s+(?:to|into)\s+(.+)", q, re.I)
    if conversion:
        return "unit_conversion", {
            "value": float(conversion[1]),
            "unit": conversion[2],
            "target": conversion[3],
        }
    molar = re.fullmatch(r"(?:find |calculate )?(?:molar|molecular) mass (?:of )?([A-Za-z0-9()]+)", q, re.I)
    if molar:
        return "molecular_mass", {"formula": molar[1]}
    if low.startswith("formula sheet"):
        term = re.sub(r"^formula sheet\s*(?:for\s+)?", "", low)
        return "formula_registry", {"search": term} if term else {}
    if low.startswith(("practice exam", "practice test")):
        topics = [t for t in assessment.TOPICS if t in low]
        if not topics:
            raise ValueError("Name one or more practice topics: " + ", ".join(assessment.TOPICS))
        return "practice_exam", {"topics": topics}
    if low.startswith(("study plan", "plan my study")):
        minutes = re.search(r"(\d+)\s*min", low)
        days = re.search(r"(\d+)\s*days?", low)
        if not minutes or not chosen:
            raise ValueError(
                "Supply a topic and available minutes per day, e.g. study plan for torque, 45 minutes for 5 days."
            )
        return "study_plan", {
            "topics": [chosen],
            "minutes": int(minutes[1]),
            "days": int(days[1]) if days else 7,
        }
    if mode == "practice" or low.startswith(("practice ", "quiz me")):
        topic = next((t for t in assessment.TOPICS if t in (explicit or low)), chosen)
        if topic not in assessment.TOPICS:
            raise ValueError("Choose a practice topic: " + ", ".join(assessment.TOPICS))
        return "practice", {
            "topic": topic,
            **{k: context[k] for k in ("seed", "style", "difficulty") if k in context},
        }
    difference = re.fullmatch(
        r"(?:derive|differentiate|find the derivative of)\s+(.+?)\s+(?:using|from|by) first principles",
        q,
        re.I,
    )
    if difference:
        return "first_principles", {"expr": difference[1]}
    if mode == "socratic" and chosen:
        return "teach", {"topic": chosen, "mode": mode}
    if any(word in low for word in ("plot", "visualize", "simulate", "graph y")):
        kind = next(
            (
                k
                for k in (
                    "ellipse",
                    "circle",
                    "tetrahedron",
                    "oscillation",
                    "ball",
                    "vectors",
                    "orbital",
                    "motion",
                    "waves",
                    "probability",
                    "circuit",
                    "neuron",
                )
                if k in low
            ),
            "function",
        )
        if "electric field" in low:
            kind = "electric_field"
        expr = re.sub(r"^(?:plot|visualize|graph)\s+(?:y\s*=\s*)?", "", q, flags=re.I)
        return "visualization", {
            "kind": kind,
            "params": context.get("params", {"expression": expr} if kind == "function" else {}),
        }
    if ("->" in q or "→" in q) and ("+" in q or low.startswith("balance")):
        return "balance", {
            "equation": re.sub(
                r"^balance\s*(?:(?:the |this )?(?:chemical )?equation\s*)?:?\s*", "", q, flags=re.I
            )
        }
    for term, name in (
        ("angular momentum", "angular_momentum"),
        ("momentum about", "angular_momentum"),
        ("rotational kinetic energy", "rotational_energy"),
        ("torque", "torque"),
    ):
        if term in low and (re.search(r"\d", q) or low.startswith(("calculate", "find", "compute"))):
            values = {}
            pattern = r"([+-]?\d+(?:\.\d+)?)\s*(kg\s*[·* ]?\s*m(?:\^?2|²)|g\s*[·* ]?\s*cm(?:\^?2|²)|rad/s(?:\^2|²)?)(?!\w)"
            for raw, unit in re.findall(pattern, q, re.I):
                u = re.sub(r"\s+", "", unit.lower()).replace("²", "^2")
                if u.startswith(("kg", "g")):
                    k = "I"
                    u = "kg*m^2" if u.startswith("kg") else "g*cm^2"
                else:
                    k = "alpha" if "^2" in u else "omega"
                if k in values:
                    raise ValueError("Provide one unambiguous value per named quantity.")
                values[k] = {"value": float(raw), "unit": u}
            return "physics", {"formula": name, "values": values}
    for prefix, name in (
        ("differentiate", "differentiate"),
        ("derivative of", "differentiate"),
        ("integrate", "integrate"),
        ("simplify", "expression_evaluator"),
        ("evaluate", "expression_evaluator"),
        ("calculate", "expression_evaluator"),
        ("factor", "factor"),
        ("expand", "expand"),
        ("check identity", "identity_checker"),
        ("solve", "equation_solver"),
    ):
        if low.startswith(prefix + " ") or low.startswith(prefix + ":"):
            expr = q[len(prefix) :].strip(" :")
            expr = re.sub(r"^(?:(?:the|this) )?(?:quadratic |linear )?equation\s*:?\s*", "", expr, flags=re.I)
            expr = re.sub(r"\s+for x$", "", expr, flags=re.I)
            return name, {"expr": expr}
    if re.fullmatch(r"[0-9xyzt.+*/()^=\s-]+", q):
        return "equation_solver" if "=" in q else "expression_evaluator", {"expr": q}
    if chosen:
        confused = bool(context.get("confused") or CONFUSION.search(q))
        if re.search(r"deriv(?:e|ation)", low) and chosen in teaching.DERIVATIONS and not confused:
            mode = "derive"
        return "teach", {
            "topic": chosen,
            "mode": mode,
            "confused": confused,
            "attempt": context.get("attempt", 0),
            "concise": bool(context.get("concise")),
        }
    return None, None
