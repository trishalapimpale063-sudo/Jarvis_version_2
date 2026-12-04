"""Original lesson cards and worked derivations. Topic connections drive local routing."""

import re
import json
from importlib.resources import files
from .output import answer

# Subject, related vocabulary, prerequisite, principle, analogy, worked example, misconception, check.
CARDS = {}


def card(name, subject, aliases, prior, principle, analogy, example, mistake, check):
    CARDS[name] = dict(
        subject=subject,
        aliases=aliases.split("|"),
        prerequisite=prior,
        principle=principle,
        analogy=analogy,
        example=example,
        mistake=mistake,
        check=check,
    )


card(
    "ellipse",
    "mathematics",
    "ellipses|conic sections|conic-sections|two foci|sum of distances",
    "distance between two points",
    "An ellipse is the set of points whose distances to two fixed foci add to the same length, 2a.",
    "Imagine a loop of string stretched by a pencil around two pins. As the pencil moves, the two straight pieces trade length while their total stays fixed.",
    "With a = 5 and c = 3, b² = 25 − 9 = 16. At (0,4) each focus is 5 units away, so the sum is 10.",
    "The constant is the sum of distances. A constant absolute difference defines a hyperbola.",
    "If the distance to one focus grows by 1 cm, what happens to the other distance?",
)
card(
    "torque",
    "physics",
    "moment of force|turning effect|rotational motion|door hinge",
    "perpendicular distance from an axis",
    "Torque describes how a force tends to change rotation about a chosen axis. Its magnitude is force times perpendicular lever arm.",
    "Push a door near the hinge, then imagine the same push at the handle. The handle gives the force a longer lever arm.",
    "A 3 N force perpendicular to a lever 0.4 m from its pivot gives 1.2 N·m.",
    "Only the perpendicular component contributes. A force directed through the pivot has zero torque.",
    "What happens to the torque if the line of action passes through the pivot?",
)
card(
    "angular momentum",
    "physics",
    "moment of inertia|spinning wheel|angular velocity",
    "angular speed and axis of rotation",
    "For a rigid body rotating about a principal axis, L = Iω. Its sign follows the chosen positive sense of rotation.",
    "A wheel stores more angular momentum at the same spin rate when more mass sits far from its axle.",
    "For I = 2 kg·m² and ω = −3 rad/s, L = −6 kg·m²/s.",
    "In a general three-dimensional rotation, angular momentum and angular velocity can point in different directions.",
    "At fixed angular speed, what happens to L when I doubles?",
)
card(
    "hybridization",
    "chemistry",
    "hybridisation|tetrahedral|vsepr|molecular geometry",
    "valence orbitals and electron domains",
    "Hybridization is a bonding model. Four electron domains around carbon in methane correspond to an sp³ description and an approximately tetrahedral arrangement.",
    "Four directions toward alternating corners of a cube leave more room between bonds than four directions in one plane.",
    "In CH₄, four bonding pairs give four C–H directions with ideal angles of about 109.47°.",
    "Electron-domain geometry includes lone pairs. Molecular shape describes positions of atoms.",
    "Why can four electron domains yield a bent molecule when two domains are lone pairs?",
)
card(
    "stoichiometry",
    "chemistry",
    "mole ratio|balanced equation|moles",
    "conservation of atoms",
    "Balanced coefficients compare amounts of substances in moles.",
    "A recipe counts portions. Its coefficients compare counts, even when portions have different masses.",
    "In 2 H₂ + O₂ → 2 H₂O, one mole of O₂ corresponds to two moles of H₂O.",
    "A coefficient gives a mole ratio, not generally a mass ratio.",
    "Can the coefficients give a mass ratio directly?",
)
card(
    "hyperconjugation",
    "chemistry",
    "sigma bond delocalization|organic chemistry",
    "sigma bonds and neighbouring orbitals",
    "An occupied sigma bond can overlap a neighbouring suitably aligned empty or partially filled orbital or a pi system.",
    "Draw adjacent orbitals side by side. Rotating them away from alignment reduces overlap.",
    "In an ethyl carbocation, adjacent C–H sigma bonds can donate electron density toward the empty p orbital.",
    "Resonance drawings describe a single delocalized system.",
    "Which adjacent orbitals need to align?",
)
card(
    "binary search",
    "computer science",
    "sorted array|halve the search interval|divide the search space",
    "ordered lists and indexes",
    "Inspect the middle of a sorted sequence. Ordering tells you which half can still contain the target.",
    "Open an alphabetized dictionary near the middle and decide which half can contain the word.",
    "To find 7 in [1,3,5,7,9], first inspect 5, then inspect 7 in the remaining right half.",
    "Discarding half is justified only when the data obeys the ordering assumption.",
    "What breaks if the list is unsorted?",
)
card(
    "loops",
    "computer science",
    "for loop|accumulator|dry run|output prediction|iteration",
    "variables and assignment",
    "A loop repeats a block once for each selected item. A trace records each variable after an iteration.",
    "Imagine updating a running total at a checkout after every item.",
    "For total initially 0 and values [2,3,1], total += value produces totals [2,5,6].",
    "Resetting the accumulator inside the loop erases earlier work.",
    "What would the second total be if total started at 10?",
)
card(
    "derivative",
    "mathematics",
    "first principles|instantaneous rate|tangent slope|differentiation",
    "slope of a secant and limits",
    "The derivative is the limit of the difference quotient when the increment approaches zero.",
    "Compare slopes between two points on a curve, then slide the second point toward the first.",
    "For f(x)=x², [f(x+h)−f(x)]/h = 2x+h for h≠0, tending to 2x.",
    "Setting h=0 before cancellation gives an undefined quotient.",
    "Why must h be nonzero while simplifying?",
)
card(
    "neural network",
    "computer science",
    "artificial intelligence|perceptron|machine learning|neuron",
    "weighted sums and functions",
    "A unit combines input values with weights and a bias, then applies an activation function.",
    "Think of a decision made from several cues, each assigned a different weight.",
    "For x=[1,2], w=[2,−1], b=1, the weighted sum is 1. ReLU returns 1.",
    "A learned association alone does not show a causal relationship.",
    "If ReLU receives −3, what does it return?",
)
card(
    "equilibrium",
    "chemistry",
    "reversible reaction|dynamic equilibrium",
    "forward and reverse reaction rates",
    "At dynamic equilibrium the forward and reverse rates match, so macroscopic amounts remain steady under fixed conditions.",
    "Two rooms can keep steady populations even as equal numbers walk in opposite directions.",
    "Equal forward and reverse rates can coexist with unequal concentrations.",
    "Equal rates do not require equal concentrations.",
    "What could remain constant while molecules keep reacting?",
)
card(
    "waves",
    "physics",
    "superposition|wave interference|oscillations",
    "displacement and phase",
    "In a linear medium overlapping waves add their signed displacements.",
    "Two small ripples can produce a taller crest when their crests meet.",
    "Displacements +2 cm and −1 cm add to +1 cm.",
    "Adding amplitudes as positive numbers loses phase information.",
    "What happens where two equal waves have opposite signed displacements?",
)
card(
    "scientific reasoning",
    "scientific reasoning",
    "hypothesis|causation|control group|scientific method",
    "observations and testable predictions",
    "A hypothesis makes predictions that can be checked against observations. Controls help isolate possible causes.",
    "Compare two otherwise similar sets of seedlings with different amounts of light.",
    "A correlation between light and growth motivates a controlled comparison.",
    "A correlation alone leaves alternative explanations open.",
    "Which factors would you keep fixed?",
)
card(
    "probability",
    "mathematics",
    "sample space|independent events|probabilities",
    "fractions and sets",
    "For equally likely outcomes, probability is favourable outcomes divided by total outcomes.",
    "Picture tickets of equal size drawn from a bag.",
    "A fair six-sided die has three even faces, so the probability of an even roll is 1/2.",
    "Counting outcomes directly assumes equal likelihood.",
    "When would counting faces give the wrong probability?",
)
card(
    "electric current",
    "physics",
    "current electricity|ohmic|ohm's law",
    "potential difference and charge",
    "Current is the signed rate of charge flow. For an ohmic resistor, voltage equals current times resistance.",
    "Track the charge crossing a marked section of a virtual circuit each second.",
    "An ideal 4 Ω resistor with 2 V across it carries 0.5 A.",
    "Constant resistance is a model assumption.",
    "At the same voltage, what happens if resistance doubles?",
)
card(
    "data structures",
    "computer science",
    "stack|queue|dictionary|hash map",
    "collections and operations",
    "A stack removes the latest item added. A queue removes the earliest outstanding item.",
    "Compare lifting the top plate from a stack with serving the first person in a queue.",
    "After adding A then B, a stack removes B first; a queue removes A first.",
    "Choosing a structure changes which operation is convenient.",
    "Which structure preserves arrival order?",
)
card(
    "functions",
    "computer science",
    "python function|return value|parameter|programming fundamentals",
    "variables and expressions",
    "A function maps its arguments through a sequence of operations and can return a result.",
    "A function call is like giving a recipe specific quantities.",
    "def double(x): return x * 2 produces 8 when called with 4.",
    "Printing a value and returning it have different effects.",
    "What value can a caller reuse after return x * 2?",
)
card(
    "atomic structure",
    "chemistry",
    "atomic number|isotopes|neutrons",
    "protons, neutrons and electrons",
    "Atomic number counts protons. Isotopes of an element differ in neutron count.",
    "An element keeps its identity when the nucleus has the same number of protons.",
    "Carbon-13 has 6 protons and 7 neutrons.",
    "Mass number counts nucleons, whereas standard atomic weight reflects natural samples.",
    "How many neutrons are in carbon-12?",
)

for lesson in json.loads(files("athena").joinpath("lessons.json").read_text("utf8")):
    card(*lesson)

# Definitions, ordered justified transformations, final expression and conditions.
DERIVATIONS = {
    "ellipse": (
        "Use foci (−c,0) and (c,0). Let r₁ and r₂ be their distances to (x,y).",
        [
            "The defining condition is r₁+r₂=2a. Isolate r₁=2a−r₂.",
            "Squaring gives r₁²−r₂²=4a²−4ar₂. Expanding the squared distances also gives r₁²−r₂²=4cx.",
            "Equate these expressions to obtain ar₂=a²−cx. Square using r₂²=(x−c)²+y².",
            "Expand and cancel the matching −2a²cx terms: (a²−c²)x²+a²y²=a²(a²−c²).",
            "Set b²=a²−c² and divide by a²b². Conversely |x|≤a, so a²±cx>0 and the distance signs used in squaring are valid.",
        ],
        "x²/a² + y²/b² = 1",
        "a>c≥0; origin at the midpoint, horizontal major axis; b²=a²−c².",
    ),
    "derivative": (
        "Let f(x)=x² and let h be a nonzero increment.",
        [
            "Start with [f(x+h)−f(x)]/h.",
            "Expand (x+h)²−x²=2xh+h².",
            "Divide by h to obtain 2x+h.",
            "Take the limit h→0.",
        ],
        "f′(x)=2x",
        "x is real; simplify for h≠0 before taking the limit.",
    ),
    "straight line": (
        "Let (x₁,y₁) lie on a line of slope m.",
        [
            "Between distinct points, m=(y−y₁)/(x−x₁).",
            "Multiply by x−x₁. The resulting equation also holds at the original point.",
        ],
        "y−y₁=m(x−x₁)",
        "A vertical line is represented separately by x=x₁.",
    ),
    "point to line": (
        "The normal to Ax+By+C=0 is (A,B).",
        [
            "Choose a point Q on the line and a point P=(u,v).",
            "Project P−Q onto (A,B)/√(A²+B²).",
            "Use A Qx+B Qy=−C, then take the absolute value.",
        ],
        "d=|Au+Bv+C|/√(A²+B²)",
        "A and B cannot both be zero.",
    ),
    "parabola": (
        "Choose focus (p,0) and directrix x=−p.",
        [
            "Set the distance to the focus equal to the distance to the directrix.",
            "Square both distances: (x−p)²+y²=(x+p)².",
            "Cancel x² and p² on both sides.",
        ],
        "y²=4px",
        "p>0; the vertex is at the origin and the axis points right.",
    ),
    "hyperbola": (
        "Let the absolute difference of distances to (±c,0) equal 2a.",
        [
            "On the right branch r₁−r₂=2a, so r₁=2a+r₂.",
            "Squaring and subtracting r₂² gives 4cx=4a²+4ar₂.",
            "Square ar₂=cx−a² and expand to obtain (c²−a²)x²−a²y²=a²(c²−a²).",
            "Set b²=c²−a² and divide. Reflection in the y axis gives the other branch.",
        ],
        "x²/a²−y²/b²=1",
        "c>a>0; the focal axis is horizontal.",
    ),
    "arithmetic series": (
        "Take n terms with first term a and common difference d.",
        [
            "Write the sum in forward and reverse order.",
            "Add the two forms termwise. Each of the n pairs sums to 2a+(n−1)d.",
            "Divide the doubled sum by 2.",
        ],
        "Sₙ=n[2a+(n−1)d]/2",
        "n is a positive integer.",
    ),
    "pythagorean identity": (
        "A unit-circle point at angle t has coordinates (cos t,sin t).",
        ["The circle has equation x²+y²=1.", "Substitute the coordinates into the equation."],
        "cos²t+sin²t=1",
        "Any real angle t.",
    ),
    "binomial square": (
        "Take the product (a+b)(a+b).",
        [
            "Distribute a across the second factor, giving a²+ab.",
            "Distribute b, giving ba+b².",
            "Combine the two equal cross terms.",
        ],
        "(a+b)²=a²+2ab+b²",
        "The factors commute.",
    ),
}


def topic_for(text, subject=None):
    text = " ".join(re.findall(r"[\w]+", text.lower()))
    scores = []
    for key in set(CARDS) | set(DERIVATIONS):
        item = CARDS.get(key, {})
        if subject and item.get("subject", "mathematics") != subject:
            continue
        phrases = [key, *item.get("aliases", [])]
        score = max(
            (
                len(p.split()) + 1
                for p in phrases
                if re.search(r"\b" + re.escape(p.replace("-", " ")) + r"\b", text)
            ),
            default=0,
        )
        if score:
            scores.append((score, key))
    return max(scores)[1] if scores else None


MODES = (
    "beginner",
    "mastery",
    "solve",
    "exam",
    "socratic",
    "revision",
    "advanced",
    "assessment",
    "practice",
    "derive",
)


def teach(topic, mode="mastery", confused=False, attempt=0, concise=False):
    if mode == "derive" and topic not in DERIVATIONS:
        raise ValueError("Choose a supported derivation: " + ", ".join(DERIVATIONS))
    if (
        topic in DERIVATIONS
        and (mode in ("derive", "advanced", "solve") or topic not in CARDS)
        and not confused
        and mode != "socratic"
    ):
        definition, steps, final, condition = DERIVATIONS[topic]
        return answer(
            final,
            steps=[definition, *steps],
            assumptions=[condition],
            data={"topic": topic, "method": "derivation", "conditions": condition},
        )
    c = CARDS.get(topic)
    if not c:
        definition, steps, final, condition = DERIVATIONS[topic]
        return answer(
            definition + " Which relationship should connect the known quantities?",
            data={"topic": topic, "method": "guided question"},
        )
    if confused:
        method, body = ("worked example", c["example"]) if attempt % 2 == 0 else ("analogy", c["analogy"])
    elif mode in ("socratic", "assessment"):
        method, body = "guided question", c["check"]
    elif mode == "beginner":
        method, body = "analogy", c["analogy"] + " " + c["principle"]
    elif mode == "revision":
        method, body = "revision", c["principle"] + " Watch for this: " + c["mistake"]
    elif mode == "exam":
        method, body = "practice rubric", c["principle"] + " " + c["example"]
    elif mode == "solve":
        method, body = "worked example", c["example"]
    else:
        method, body = "concept explanation", c["principle"]
    if confused and attempt >= 2 and mode != "socratic":
        method, body = "prerequisite check", f"Let us start with {c['prerequisite']}. {c['check']}"
    if confused and mode == "socratic":
        body = c["check"]
    data = {
        "topic": topic,
        "subject": c["subject"],
        "method": method,
        "prerequisite": c["prerequisite"],
        "understanding_check": c["check"],
    }
    steps = (
        []
        if concise or mode in ("socratic", "assessment")
        else [c["check"]]
        if confused or mode == "revision"
        else [c["example"], c["check"]]
    )
    if mode == "exam":
        data["practice_rubric"] = ["State the principle.", "Give a justified application."]
    return answer(body, data=data, steps=list(dict.fromkeys(s for s in steps if s != body)))
