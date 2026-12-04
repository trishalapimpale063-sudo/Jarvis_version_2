"""Reproducible original problems. A task never accepts a wire-supplied answer key."""

import random
from .output import answer, verified
from .teaching import CARDS

TOPICS = (
    "linear equations",
    "derivative",
    "torque",
    "stoichiometry",
    "loops",
    "probability",
    "hybridization",
    "ellipse",
)
FORMATS = ("numerical", "mcq", "short", "derivation", "comparison", "application", "conceptual", "long")
DESCRIPTIVE = {
    "ellipse": (
        "Derive the standard ellipse equation for horizontal foci.",
        [
            "State the constant sum of focal distances.",
            "Choose foci (±c,0) and isolate a distance before squaring.",
            "Show the expansion and define b²=a²−c².",
            "State the standard equation and the conditions a>c≥0.",
        ],
    ),
    "hybridization": (
        "Compare electron-domain geometry and molecular shape in a species with two bonds and two lone pairs around its central atom.",
        [
            "Count four electron domains.",
            "Describe their ideal tetrahedral arrangement.",
            "Describe the molecular shape as bent.",
            "Distinguish the role of lone pairs in the two descriptions.",
        ],
    ),
}


def item(topic, seed, difficulty, style):
    rng = random.Random(seed)
    upper = {"beginner": 5, "standard": 10, "advanced": 20}[difficulty]
    a, b = rng.randint(2, upper), rng.randint(2, upper)
    if topic in DESCRIPTIVE and style != "mcq":
        q, rubric = DESCRIPTIVE[topic]
        return dict(
            prompt=q,
            key=None,
            rubric=rubric,
            solution=" ".join(rubric),
            unit="",
            subject=CARDS[topic]["subject"],
        )
    if topic == "linear equations":
        q, key, steps, unit, subject = (
            f"Solve for x: {a}*x + {b} = {a * (b + 1) + b}.",
            str(b + 1),
            f"Subtract {b} from both sides and divide by {a}.",
            "",
            "mathematics",
        )
    elif topic == "derivative":
        q, key, steps, unit, subject = (
            f"Differentiate {a}*x^2 + {b} with respect to x.",
            f"{2 * a}*x",
            f"The constant differentiates to zero and the power rule gives {2 * a}*x.",
            "",
            "mathematics",
        )
    elif topic == "torque":
        q, key, steps, unit, subject = (
            f"A rigid wheel has I={a} kg*m^2 and alpha={b} rad/s^2 about its fixed axis. Find the net torque in N*m.",
            str(a * b),
            f"Multiply I by alpha: {a} × {b} = {a * b}.",
            "N*m",
            "physics",
        )
    elif topic == "stoichiometry":
        q, key, steps, unit, subject = (
            f"In 2 H2 + O2 -> 2 H2O, how many moles of water correspond to {a} mol O2 with excess H2?",
            str(2 * a),
            f"Use the 2:1 water to oxygen ratio: 2 × {a} = {2 * a}.",
            "mol",
            "chemistry",
        )
    elif topic == "probability":
        q, key, steps, unit, subject = (
            f"A bag contains {a} red and {b} blue equal-size tokens. One is picked uniformly. Find P(red).",
            f"{a}/{a + b}",
            "Divide the number of red tokens by the total number of tokens.",
            "",
            "mathematics",
        )
    elif topic == "loops":
        q, key, steps, unit, subject = (
            f"total starts at {a}. A loop adds 1, then {b}. What is the final total?",
            str(a + 1 + b),
            f"The intermediate total is {a + 1}. Adding {b} gives {a + 1 + b}.",
            "",
            "computer science",
        )
    elif topic == "ellipse":
        q, key, steps, unit, subject = (
            "An ellipse has semiaxes 5 and 4. What is the distance from its centre to either focus?",
            "3",
            "c²=5²−4²=9, so c=3.",
            "",
            "mathematics",
        )
    else:
        q, key, steps, unit, subject = (
            "How many electron domains surround the central carbon atom in methane?",
            "4",
            "There are four bonding domains and no lone pairs on carbon.",
            "",
            "chemistry",
        )
    result = dict(
        prompt=q,
        key=key,
        solution=steps,
        rubric=["Select the governing relation.", "Apply it and state the answer in the requested units."],
        unit=unit,
        subject=subject,
    )
    if style == "mcq":
        from .mathematics import parse

        correct = parse(key).value
        choices = [str(correct + i) for i in (0, 1, -1, 2)]
        if len(set(choices)) != 4 or sum(parse(c).value.equals(correct) is True for c in choices) != 1:
            raise ValueError("Could not construct unique distractors.")
        rng.shuffle(choices)
        result["options"] = choices
    return result


def question(topic, seed=1, difficulty="standard", style="numerical", show_key=False):
    content = item(topic, seed, difficulty, style)
    ticket = {"topic": topic, "seed": seed, "difficulty": difficulty, "style": style}
    descriptive = content["key"] is None
    if not descriptive and style in ("long", "conceptual", "comparison", "derivation"):
        raise ValueError("Choose ellipse or hybridization for an extended response.")
    data = {
        "ticket": ticket,
        "subject": content["subject"],
        "learning_objective": content["prompt"],
        "origin": "generated practice",
        "rubric": content["rubric"],
        "difficulty": difficulty,
        "verification": "curated rubric" if descriptive else "deterministic key",
        "options": content.get("options", []),
        "format": "written" if descriptive else style,
    }
    if show_key:
        data.update(expected_answer=content["key"], solution=content["solution"])
    return answer(content["prompt"], data=data)


def validate_options(ticket, options):
    from .mathematics import parse, VARIABLES
    import sympy as sp

    task = item(**ticket)
    if task["key"] is None:
        raise ValueError("Use a ticket with a mathematical answer key.")
    x = VARIABLES["x"]

    def equivalent(left, right):
        return sp.simplify(left.value - right.value) == 0 and left.domain(x) == right.domain(x)

    exprs = [parse(option) for option in options]
    key = parse(task["key"])
    hits = [i for i, v in enumerate(exprs) if equivalent(v, key)]
    duplicate = any(equivalent(v, w) for i, v in enumerate(exprs) for w in exprs[i + 1 :])
    valid = len(hits) == 1 and not duplicate
    return answer(
        "Valid option set." if valid else "Revise these options.",
        data={"valid": valid, "correct_option_indices": hits, "duplicates": duplicate},
        steps=["The learner must have one correct option and distinct choices."],
    )


def evaluate(ticket, response, unit="", work=None):
    from .mathematics import parse, VARIABLES
    import sympy as sp

    task = item(**ticket)
    if task.get("options") and response.strip().upper() in ("A", "B", "C", "D"):
        response = task["options"][ord(response.strip().upper()) - ord("A")]
    if task["key"] is None:
        return answer(
            "Use the criteria below to review the written response.",
            data={"verdict": "review_required", "rubric": task["rubric"], "observed_gap": None},
            limitations=["An educator or learner must judge the reasoning against this rubric."],
        )
    gold = parse(task["key"])
    attempt = parse(response)
    same_value = sp.simplify(gold.value - attempt.value) == 0
    domain_ok = attempt.domain(VARIABLES["x"]) == gold.domain(VARIABLES["x"])
    aliases = {"N·m": "N*m", "N m": "N*m", "mol": "mol", "moles": "mol"}
    unit_ok = aliases.get(unit, unit) == task["unit"]
    correct = same_value and domain_ok and unit_ok
    feedback = []
    if work:
        from .mathematics import equation

        for i, line in enumerate(work):
            l, r = equation(line)
            if ticket["topic"] == "linear equations" and (l.value.free_symbols | r.value.free_symbols):
                from .mathematics import symbolic

                solved = symbolic("solve", line)
                ok = solved["data"]["solution_set"] == str(sp.FiniteSet(gold.value))
            else:
                ok = sp.simplify(l.value - r.value) == 0 and l.domain(VARIABLES["x"]) == r.domain(
                    VARIABLES["x"]
                )
            feedback.append(
                {
                    "step": i + 1,
                    "valid": ok,
                    "detail": "Equality checks out." if ok else "Recheck this equality or its domain.",
                }
            )
    gap = (
        None
        if correct
        else "unit"
        if same_value and not unit_ok
        else "domain"
        if same_value
        else "final expression"
    )
    if correct and any(not s["valid"] for s in feedback):
        gap = "intermediate equality"
        correct = False
    msg = "Correct for this practice item." if correct else "Review the " + gap + " in this attempt."
    return answer(
        msg,
        data={
            "verdict": "correct" if correct else "needs_review",
            "observed_gap": gap,
            "steps_reviewed": feedback,
            "topic": ticket["topic"],
            "expected_unit": task["unit"],
            "recommendation": "Try a fresh variation."
            if correct
            else "Rework this relation, then try a new variation.",
        },
        steps=[task["solution"]],
        checks=[
            verified(
                "Compared exact expressions, original real domains, units and supplied intermediate equalities."
            )
        ],
    )
