"""Select the relevant design deliverables and validate them before handoff."""

from .briefs import MODE_TERMS, PROFILES, direction, extract, select_profile
from .experience import (
    dashboard,
    hub,
    layout,
    reactive,
    scene,
    slides,
    validate_layout,
    validate_motion,
    validate_scene,
)
from .review import accessibility
from .system import hex_color, rgb, tokens, validate_tokens

HANDOFF = {
    "forge": "Implement the validated component, event and responsive specifications.",
    "titan": "Confirm the audience, conversion objective and commercial positioning.",
    "oracle": "Research current evidence or documentation for the proposed direction.",
    "quantum": "Verify dataset provenance, units and comparisons before publication.",
    "athena": "Review the accuracy and sequence of educational material.",
    "nexus": "Assess feasibility trade-offs between the proposed directions.",
    "atlas": "Estimate authorized production costs using confirmed quantities.",
    "sentinel": "Review privacy and permission controls for the proposed interaction.",
    "chronos": "Coordinate approved milestones and delivery dependencies.",
}


def recommendations(mode, brief):
    roles = {
        "branding": ["titan"],
        "dashboard": ["quantum", "forge"],
        "presentation": ["oracle"],
        "critique": ["forge"],
        "direction": ["nexus"],
        "image": ["titan"],
    }.get(mode, ["forge"])
    q = brief["original_request"].lower()
    signals = {
        "athena": ("educational", "lesson"),
        "atlas": ("budget", "cost estimate"),
        "sentinel": ("privacy", "permission review"),
        "chronos": ("milestone", "schedule delivery"),
        "oracle": ("research reference",),
    }
    roles = list(dict.fromkeys([*roles, *(k for k, v in signals.items() if any(w in q for w in v))]))
    return [
        {"type": "delegation_suggestion", "agent_id": role, "objective": HANDOFF[role]} for role in roles[:4]
    ]


def create(mode, query, objective, data, constraints, assets, verified, observations=None):
    brief = extract(query, objective, data.get("brief", {}), constraints)
    profile = select_profile(brief)
    art = direction(brief, profile)
    design = {
        "schema_version": "muse.design/1",
        "mode": mode,
        "brief": brief,
        "direction": art,
        "tokens": tokens(
            art["primary"],
            data.get("theme", "light"),
            profile in ("editorial", "portfolio") or "Editorial" in art["selected"],
        ),
        "assets": assets,
        "limitations": list(brief["open_questions"]),
    }
    if mode in ("website", "app", "design-system", "prototype", "dashboard", "direction"):
        design["layout"] = layout(brief, profile, mode)
    if mode == "branding":
        design["branding"] = {
            "identity": brief.get("brand") or "Working identity pending approval",
            "objective": brief.get("business_objective", brief["purpose"]),
            "original_artwork": [a["sha256"] for a in assets],
            "primary": art["primary"],
            "image_direction": art["imagery"],
            "logo_usage": "Place the original master on a clear surface. Preserve aspect ratio, colors and lettering.",
            "clear_space": "Proposed minimum: one cap height of adjacent brand lettering; confirm against the approved master.",
            "applications": [
                "Primary lockup on packaging",
                "Single-color application only with a supplied approved variant",
            ],
            "incorrect_usage": [
                "Recoloring an approved mark",
                "Stretching a lockup",
                "Reconstructing unseen artwork",
            ],
            "legal_status": "Concept only. Trademark clearance requires a separate review.",
        }
    if mode == "3d":
        design["scene"] = scene(brief["purpose"], assets, data.get("scene", {}))
    if mode == "motion":
        design["motion"] = reactive(query + " " + objective)
    if mode == "visual-hub":
        doc = data.get("visual")
        if doc is None:
            stages = brief.get("journey") or brief.get("pages") or list(PROFILES[profile][3])
            doc = {
                "kind": "flowchart",
                "title": brief["purpose"][:100],
                "labels": [s[:52] for s in stages],
                "links": [[i, i + 1] for i in range(len(stages) - 1)],
                "explanation": "Proposed sequence from the design brief.",
            }
        design["visual_hub"] = hub(doc)
    if mode == "dashboard":
        design["dashboard"] = dashboard(data.get("dataset"), verified)
    if mode == "presentation":
        design["slides"] = slides(brief)
        if "dataset" in data:
            design["chart"] = dashboard(data["dataset"], verified)
    if mode == "image":
        design["generation_brief"] = {
            "prompt": brief["purpose"],
            "composition": art["composition"],
            "dimensions": data.get("image_size", [768, 512]),
            "reference_assets": [a["sha256"] for a in assets],
            "status": "prompt only",
        }
    if mode == "critique" or data.get("elements"):
        review = accessibility(data.get("elements", []))
        review["findings"].extend(observations or [])
        if mode == "critique" and not assets and not data.get("elements"):
            raise ValueError("Supply an authorized screenshot or declared interface elements for critique.")
        design["review"] = review
    validate_package(design)
    return design


def validate_package(d):
    allowed = {
        "schema_version",
        "mode",
        "brief",
        "direction",
        "tokens",
        "assets",
        "limitations",
        "layout",
        "scene",
        "motion",
        "review",
        "branding",
        "slides",
        "chart",
        "dashboard",
        "visual_hub",
        "generation_brief",
        "references",
        "approved_memory",
        "model_direction",
        "revision",
        "history",
        "artifact",
        "image",
    }
    if (
        type(d) is not dict
        or set(d) - allowed
        or d.get("schema_version") != "muse.design/1"
        or d.get("mode") not in MODE_TERMS
        or not isinstance(d.get("brief", {}).get("purpose"), str)
    ):
        raise ValueError("Expected a MUSE design package and a purpose.")
    if (
        not isinstance(d.get("assets"), list)
        or not isinstance(d.get("limitations"), list)
        or not isinstance(d["brief"].get("open_questions"), list)
    ):
        raise ValueError("Provide asset, limitation and open-question lists.")
    for key in ("selected", "rationale", "composition", "primary_action"):
        if not isinstance(d.get("direction", {}).get(key), str) or not d["direction"][key].strip():
            raise ValueError("Missing creative direction field: " + key)
    required = {
        "website": "layout",
        "app": "layout",
        "design-system": "layout",
        "prototype": "layout",
        "direction": "layout",
        "critique": "review",
        "3d": "scene",
        "motion": "motion",
        "branding": "branding",
        "presentation": "slides",
        "dashboard": "dashboard",
        "visual-hub": "visual_hub",
        "image": "generation_brief",
    }
    if required.get(d["mode"]) not in d:
        raise ValueError("Missing required deliverable for the selected mode.")
    validate_tokens(d["tokens"])
    if "primary" in d["brief"] and d["tokens"]["color"]["primary"] != hex_color(rgb(d["brief"]["primary"])):
        raise ValueError("Revision conflicts with the approved primary brand color.")
    if "layout" in d:
        validate_layout(d["layout"])
    if "scene" in d:
        validate_scene(d["scene"])
    if "motion" in d:
        validate_motion(d["motion"]["timeline"])
    if "visual_hub" in d:
        hub(d["visual_hub"]["document"])
    for k in ("chart", "dashboard"):
        if k in d and d[k].get("state") == "ready":
            visual = d[k]["chart"]
            hub(visual["document"])
    if "slides" in d and (
        not isinstance(d["slides"], list)
        or not d["slides"]
        or any(s["order"] != i or not s["title"] for i, s in enumerate(d["slides"], 1))
    ):
        raise ValueError("Slide order and titles must be present.")
    if "layout" in d:
        for component in d["layout"]["components"]:
            if any(role not in d["tokens"]["color"] for role in component["tokens"].values()):
                raise ValueError("Unknown component color role.")
    if "branding" in d and (
        d["branding"]["original_artwork"] != [a["sha256"] for a in d["assets"]]
        or hex_color(rgb(d["branding"]["primary"])) != d["tokens"]["color"]["primary"]
    ):
        raise ValueError("Brand specification and approved references disagree.")
    return {"valid": True, "version": d["schema_version"]}
