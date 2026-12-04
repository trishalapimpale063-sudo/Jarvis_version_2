"""Local planning recipes and conservative specialist handoff proposals."""

import re

from .workflow import Workflow, string

# Each recipe row names its inspectable deliverable and evidence for accepting it.
RECIPES = {
    "software": [
        (
            "requirements",
            "titan",
            "Define user requirements",
            "Requirements brief",
            "Each requested feature has a testable outcome",
            [],
        ),
        (
            "research",
            "oracle",
            "Check implementation dependencies",
            "Dependency note",
            "Each dependency has a documented purpose",
            [],
        ),
        (
            "design",
            "muse",
            "Design the user interaction",
            "Interaction specification",
            "Review covers each user-facing flow",
            ["requirements"],
        ),
        (
            "build",
            "forge",
            "Implement the approved scope",
            "Candidate implementation",
            "The declared build completes",
            ["design", "research"],
        ),
        (
            "privacy",
            "sentinel",
            "Review data access and permissions",
            "Privacy review",
            "Access is limited to the approved scope",
            ["requirements"],
        ),
        (
            "test",
            "forge",
            "Test the candidate against requirements",
            "Test report",
            "Each acceptance test has a recorded result",
            ["build", "privacy"],
        ),
    ],
    "research": [
        (
            "scope",
            "nexus",
            "Frame the research question",
            "Research brief",
            "Scope and assumptions are explicit",
            [],
        ),
        (
            "sources",
            "oracle",
            "Compare primary evidence",
            "Evidence ledger",
            "Claims have traceable source references",
            ["scope"],
        ),
        (
            "report",
            "oracle",
            "Draft the findings",
            "Research report",
            "Conclusions cite the evidence and qualify uncertainty",
            ["sources"],
        ),
    ],
    "study": [
        (
            "topics",
            "athena",
            "Map topics and available study time",
            "Topic checklist",
            "Topics match the stated syllabus",
            [],
        ),
        (
            "practice",
            "athena",
            "Prepare short practice blocks",
            "Revision plan",
            "Blocks fit supplied availability and include breaks",
            ["topics"],
        ),
        (
            "review",
            "athena",
            "Review practice outcomes",
            "Revision checklist",
            "Missed concepts have a follow-up exercise",
            ["practice"],
        ),
    ],
    "business": [
        (
            "market",
            "titan",
            "Define the customer and need",
            "Customer brief",
            "Each customer assumption is explicit",
            [],
        ),
        (
            "cost",
            "atlas",
            "Assess supplied cost assumptions",
            "Cost scenarios",
            "Each input has a source and unit",
            [],
        ),
        (
            "review",
            "nexus",
            "Assess feasibility and unknowns",
            "Decision brief",
            "Trade-offs and open questions are listed",
            ["market", "cost"],
        ),
    ],
    "data": [
        (
            "question",
            "quantum",
            "Specify the measurement",
            "Metric specification",
            "Units and population are defined",
            [],
        ),
        (
            "quality",
            "quantum",
            "Inspect the authorized dataset",
            "Quality report",
            "Coverage and missing values are documented",
            ["question"],
        ),
        (
            "analysis",
            "quantum",
            "Analyze the approved measurements",
            "Analysis report",
            "Results reproduce from authorized input references",
            ["quality"],
        ),
    ],
    "security": [
        (
            "scope",
            "sentinel",
            "Inventory approved assets and permissions",
            "Scope record",
            "Owner and approved boundaries are recorded",
            [],
        ),
        (
            "review",
            "sentinel",
            "Review configuration and access requirements",
            "Defensive review",
            "Each finding cites supplied evidence",
            ["scope"],
        ),
    ],
    "documents": [
        (
            "inventory",
            "chronos",
            "List supplied artifact references",
            "Document inventory",
            "All references are within authorized scope",
            [],
        ),
        (
            "draft",
            "muse",
            "Propose document structure and naming",
            "Organization proposal",
            "Each target and naming rule is recorded",
            ["inventory"],
        ),
    ],
    "reporting": [
        (
            "collect",
            "oracle",
            "Collect approved reporting inputs",
            "Source list",
            "Inputs cover the requested period",
            [],
        ),
        (
            "report",
            "chronos",
            "Prepare the recurring report definition",
            "Report specification",
            "Period, audience and evidence requirements are explicit",
            ["collect"],
        ),
    ],
    "review": [
        (
            "scope",
            "forge",
            "Inspect the authorized project specification",
            "Scope summary",
            "Requirements and repository references are recorded",
            [],
        ),
        (
            "review",
            "forge",
            "Review implementation evidence",
            "Review report",
            "Each issue references an artifact and a check",
            ["scope"],
        ),
    ],
    "quick": [
        (
            "deliver",
            "chronos",
            "Prepare the requested deliverable",
            "Requested deliverable",
            "A reviewer checks the deliverable against the objective",
            [],
        )
    ],
}
PATTERNS = {
    "software": r"\b(app|application|website|web\s*site|platform|software|frontend|backend|assistant|develop\w*)\b",
    "review": r"(code review|review (the |a )?(code|software|repository))",
    "research": r"\b(research|literature|investigat\w*|sources)\b",
    "study": r"\b(exam|study|revise|revision|syllabus|academic|homework)\b",
    "business": r"\b(business|market|startup|customer|budget)\b",
    "data": r"\b(dataset|statistics|analyse|analyze|benchmark|data analysis)\b",
    "security": r"\b(privacy|permissions|security|defensive)\b",
    "documents": r"\b(documents?|files?|slides|presentation)\b",
    "reporting": r"(recurring|weekly report|daily report)",
}


def classify(objective):
    matches = {k: len(re.findall(pattern, objective, re.IGNORECASE)) for k, pattern in PATTERNS.items()}
    if matches["review"]:
        return "review"
    if matches["software"]:
        return "software"
    return max(matches, key=matches.get) if any(matches.values()) else "quick"


def propose(objective, project_id, template=None, constraints=()):
    string(objective, "objective", 8000)
    name = template or classify(objective)
    if name not in RECIPES:
        raise ValueError("Unknown project template.")
    tasks = []
    for key, role, title, output, criterion, deps in RECIPES[name]:
        tasks.append(
            {
                "id": key,
                "title": title,
                "specialist": role,
                "objective": f"{title} for this objective: {objective}"[:2000],
                "output": output,
                "criteria": [criterion],
                "inputs": [f"artifact:{p}" for p in deps] or ["approved requirements"],
                "needs": deps,
                "minutes": 25 if role == "athena" else 30,
                "operation": "verify" if key == "test" else "specialist_review",
            }
        )
    if name == "quick":
        tasks[0].update(title=objective[:200], output=objective[:500], minutes=15)
    return Workflow.parse(
        {
            "id": project_id,
            "name": objective[:180],
            "objective": objective,
            "scope": objective,
            "tasks": tasks,
            "requirements": list(constraints),
            "milestones": {"Deliverable reviewed": [tasks[-1]["id"]]},
            "completion_criteria": [t["criteria"][0] for t in tasks],
            "risks": ["Time estimates are planning defaults. Confirm effort and available resources."],
        }
    )


def delegation(w, chain=()):
    if "chronos" in chain or len(chain) != len(set(chain)):
        raise ValueError("Circular specialist delegation.")
    return [
        {
            "task": t.id,
            "agent_id": t.specialist,
            "objective": t.objective or t.title,
            "inputs": t.inputs,
            "expected_output": t.output,
            "depends_on": t.predecessors,
            "acceptance": t.criteria,
            "permissions": sorted(t.grants),
            "resources": t.demand,
            "budget": t.costs,
            "dispatch": "host_review"
            if t.specialist in chain or t.specialist == "chronos"
            else "jarvis_proposal",
        }
        for t in w.tasks
    ]
