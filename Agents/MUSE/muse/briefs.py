"""Evidence-preserving briefs and domain-sensitive design directions."""

import re

from .contracts import arr, obj
from .system import COLOR, LABELS, SHORT

BRIEF = obj(
    {
        "purpose": SHORT,
        "audience": SHORT,
        "business_objective": SHORT,
        "brand": SHORT,
        "platform": SHORT,
        "requirements": LABELS,
        "preferences": LABELS,
        "pages": LABELS,
        "journey": LABELS,
        "assets": LABELS,
        "accessibility": LABELS,
        "performance": LABELS,
        "limitations": LABELS,
        "primary": COLOR,
        "language": SHORT,
        "introduction": SHORT,
        "primary_action": SHORT,
        "content": arr(
            obj({"page": SHORT, "body": {"type": "string", "minLength": 1, "maxLength": 1500}}), 32, 0
        ),
    },
    [],
)

# Each composition carries its own task, evidence order, palette, and responsive priority.
PROFILES = {
    "visit": (
        ("museum", "exhibition", "admission", "exhibit"),
        "Visitor guide",
        "Plan a visit",
        ["Visit", "Exhibitions", "Tickets"],
        "Place access information and the visiting window before exhibition selection and ticketing.",
        "#365545",
        "approved exhibition photography",
        "A visit planner followed by exhibition listings and admission conditions",
    ),
    "catalog": (
        ("snack", "food", "shop", "product catalog", "storefront", "purchase", "e-commerce", "packaging"),
        "Product and evidence",
        "Browse products",
        ["Collection", "Product details", "Ingredients and specifications", "Ordering information"],
        "Pair the product view with its decision criteria. Keep variants beside the selection and move fulfilment details below.",
        "#325943",
        "product photography",
        "One selected item followed by a compact comparison list",
    ),
    "portfolio": (
        ("portfolio", "photographer", "artist", "gallery", "selected work", "studio"),
        "Selected works",
        "Explore a project",
        ["Selected work", "Project story", "Practice", "Contact"],
        "Lead with one completed work. Pair each image sequence with role, constraints and outcome.",
        "#803F2B",
        "documentary images",
        "A sequence of large works with a small index",
    ),
    "learning": (
        ("lesson", "school", "course", "student", "learn", "educational"),
        "Guided study",
        "Start a lesson",
        ["Learning objective", "Worked example", "Practice", "Review"],
        "Place the worked example before independent practice. Keep definitions close to their first use.",
        "#394F83",
        "annotated diagrams",
        "A reading column with an optional contents rail",
    ),
    "operations": (
        ("dashboard", "analytics", "admin", "metric", "monitor", "control panel", "agent activity"),
        "Operations ledger",
        "Inspect a record",
        ["Overview", "Activity", "Record details", "Settings"],
        "Order information by decision urgency. Keep time range, units and source beside each measured value.",
        "#285565",
        "data tables",
        "A filter bar above a detail table with one contextual panel",
    ),
    "assistant": (
        ("assistant", "conversation", "voice", "chat interface", "microphone"),
        "Conversation workspace",
        "Start an interaction",
        ["Conversation", "Activity", "Permissions", "Settings"],
        "Anchor the input below the event history. Put the current verified runtime state next to its control.",
        "#3E527C",
        "runtime state diagram",
        "Chronological transcript with a quiet event rail",
    ),
    "service": (
        ("booking", "appointment", "reservation", "schedule", "service"),
        "Service guide",
        "Choose a service",
        ["Services", "Availability", "Booking details", "Confirmation"],
        "Expose prerequisites before date selection. Summarize the user's choices before confirmation.",
        "#6D4942",
        "observational photographs",
        "A step-by-step form with a persistent summary",
    ),
    "editorial": (
        ("magazine", "editorial", "story", "journal", "report", "research", "presentation"),
        "Editorial sequence",
        "Read the evidence",
        ["Overview", "Evidence", "Interpretation", "Sources"],
        "Lead with the question. Separate quoted evidence, interpretation and open questions.",
        "#764330",
        "captioned evidence",
        "A narrow text measure with marginal references",
    ),
    "product": (
        (),
        "Product narrative",
        "Explore the offering",
        ["Overview", "How it works", "Details", "Next step"],
        "Explain the user's task first, demonstrate one workflow, then make the next action available.",
        "#285B52",
        "task demonstration",
        "A single focal example followed by a linear walkthrough",
    ),
}

MODE_TERMS = {
    "revision": ("revise", "revision", "change only", "keep everything"),
    "critique": ("critique", "audit", "review this", "redesign", "contrast problems", "alignment problem"),
    "3d": ("3d", "3-d", "reconstruct", "geometry", "orbit", "front and rear"),
    "motion": ("motion", "animation", "reactive", "waveform", "transition"),
    "visual-hub": ("visual hub", "flowchart", "concept map", "process diagram"),
    "dashboard": ("dashboard", "metric", "analytics", "kpi"),
    "branding": ("branding", "visual identity", "brand identity", "logo"),
    "presentation": ("slide", "presentation", "pitch deck", "poster"),
    "design-system": ("design system", "design tokens", "type scale", "component library"),
    "prototype": ("prototype", "wireframe", "preview"),
    "app": ("application", "mobile app", "android", "assistant", "desktop app", "settings interface"),
    "website": ("website", "landing", "webpage", "home page", "homepage", "storefront", "site"),
    "image": ("generate an image", "illustration brief", "hero image"),
    "direction": ("creative direction", "art direction", "visual concept"),
}


def route(text):
    text = text.casefold()
    return next((k for k, v in MODE_TERMS.items() if any(term in text for term in v)), "direction")


def extract(query, objective, supplied, constraints):
    supplied = dict(supplied)
    brief = {
        "purpose": supplied.get("purpose", objective),
        "original_request": query,
        "constraints": constraints,
        "requirements": [],
        "preferences": [],
        "pages": [],
        "assets": [],
        **supplied,
    }
    # Preserve the original wording for free-text requirements and make extraction provenance explicit.
    for clause in re.split(r"[.;\n]+", query):
        clause = clause.strip()
        key = (
            "requirements"
            if re.search(r"\b(must|required|needs? to|has to)\b", clause, re.I)
            else ("preferences" if re.search(r"\b(prefer|ideally|would like)\b", clause, re.I) else None)
        )
        if key and clause and clause not in brief[key]:
            brief[key] = [*brief[key], clause]
    if "audience" not in brief:
        m = re.search(
            r"\b(?:audience is|aimed at|used by|targeting|intended for)\s+([^.;\n]{2,120})", query, re.I
        )
        if m:
            brief["audience"] = m.group(1).strip()
    brief["open_questions"] = [
        f"Confirm {k.replace('_', ' ')} before approval."
        for k in ("audience", "business_objective", "platform")
        if k not in brief
    ]
    return brief


def select_profile(brief):
    text = " ".join(
        [brief["purpose"], brief["original_request"], *brief["requirements"], *brief["pages"]]
    ).casefold()
    return max(
        PROFILES,
        key=lambda k: (
            sum(len(t.split()) for t in PROFILES[k][0] if t in text) + (0.1 if k == "product" else 0)
        ),
    )


def direction(brief, profile):
    _, name, action, _, rationale, primary, imagery, composition = PROFILES[profile]
    alternate = "editorial" if profile != "editorial" else "product"
    alt = PROFILES[alternate]
    art = {
        "selected": name,
        "rationale": rationale,
        "composition": composition,
        "primary_action": brief.get("primary_action", action),
        "imagery": imagery,
        "primary": brief.get("primary", primary),
        "audience": brief.get("audience"),
        "alternative": {
            "name": alt[1],
            "composition": alt[7],
            "tradeoff": "Use when the audience prioritizes explanation over the primary task.",
        },
        "constraints_to_test": [*brief.get("performance", []), *brief["requirements"]],
        "material": "Preserve the source artwork and its natural proportions.",
        "lighting": "Use consistent diffuse lighting for documentary assets.",
        "interaction": "Keep one clear action per decision point.",
        "feasibility": "Semantic HTML and responsive CSS suffice for the base composition.",
        "accessibility": "Keep reading order and action labels consistent at all widths.",
    }
    preferences = " ".join([brief["original_request"], *brief["preferences"]]).lower()
    styles = {
        "minimalist": (
            "Minimalist",
            "Separate content with spacing and alignment; reserve the accent for the next action.",
        ),
        "cinematic": (
            "Cinematic",
            "Open with one wide establishing image and a short caption. Keep controls on a stable solid surface.",
        ),
        "industrial": (
            "Industrial",
            "Use specification labels, aligned dimensions and an orthographic detail view.",
        ),
        "organic": ("Organic", "Use a close material study beside plain, generously spaced descriptions."),
        "premium": (
            "Product study",
            "Give the approved product image the largest area and set evidence in a restrained caption column.",
        ),
        "futuristic": (
            "Instrument panel",
            "Anchor changing values to fixed labels and reserve illumination for real state changes.",
        ),
        "retro": (
            "Archive index",
            "Pair dated captions with an index and controlled print-inspired framing.",
        ),
        "editorial": ("Editorial", "Use a strong headline, one lead image and a continuous reading column."),
        "scientific": ("Scientific", "Align annotated figures to their units, scale and source."),
        "corporate": (
            "Corporate",
            "Organize the page around service scope, evidence and a clear contact action.",
        ),
        "experimental": (
            "Experimental",
            "Vary image scale while retaining stable navigation and reading order.",
        ),
    }
    for term, (style, instruction) in styles.items():
        if term in preferences:
            art["selected"] = style + " / " + name
            art["composition"] = composition + ". " + instruction
            break
    return art
