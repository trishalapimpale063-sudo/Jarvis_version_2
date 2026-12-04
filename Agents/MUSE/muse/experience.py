"""Declarative product, motion, scene, presentation and Visual Hub specifications."""

import json

from .briefs import PROFILES
from .contracts import arr, check_schema, enum, obj
from .hub_contract import Visual
from .system import LABELS, POSITIVE, SHORT

STATES = {
    "listening": "microphone.capture_started",
    "processing": "request.started",
    "tool_execution": "tool.started",
    "waiting_for_confirmation": "approval.requested",
    "speaking": "audio.output_started",
    "completed": "task.completed",
    "failed": "task.failed",
    "disconnected": "connection.lost",
}
STATE_CUES = {
    "listening": "Listen for input",
    "processing": "Show the current request stage",
    "tool_execution": "Name the active tool",
    "waiting_for_confirmation": "Present the approval choice",
    "speaking": "Show audio output activity",
    "completed": "Show the result",
    "failed": "Show a recovery action",
    "disconnected": "Offer reconnection",
}
MOTION_SCHEMA = obj(
    {
        "version": {"const": "1.0"},
        "target": SHORT,
        "trigger": SHORT,
        "duration_ms": {"type": "integer", "minimum": 0, "maximum": 1000},
        "delay_ms": {"const": 0},
        "easing": enum("ease-out", "linear"),
        "property": enum("opacity", "scale"),
        "keyframes": arr(
            obj(
                {
                    "offset": {"type": "number", "minimum": 0, "maximum": 1},
                    "value": {"type": "number", "minimum": 0, "maximum": 1},
                }
            ),
            8,
            2,
        ),
        "loop": {"const": False},
        "cancel": SHORT,
        "reduced_motion": SHORT,
        "pause": SHORT,
    }
)
VECTOR = arr({"type": "number", "minimum": -10000, "maximum": 10000}, 3, 3)
DIM = obj(
    {k: {"type": "number", "exclusiveMinimum": 0, "maximum": 10000} for k in ("width", "height", "depth")}
)
DIGEST = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
TEXTURE = obj({"asset": DIGEST, "face": enum("front", "rear", "unassigned"), "mapping": SHORT})
SCENE_SCHEMA = obj(
    {
        "version": {"const": "1.0"},
        "kind": {"const": "scene specification"},
        "title": SHORT,
        "objects": arr(
            obj(
                {
                    "id": SHORT,
                    "parent": {"type": ["string", "null"]},
                    "geometry": enum("reference proxy", "box", "cylinder", "plane"),
                    "position": VECTOR,
                    "rotation_degrees": VECTOR,
                    "dimensions_mm": {"anyOf": [DIM, {"type": "null"}]},
                    "material": SHORT,
                    "textures": arr(TEXTURE, 8, 0),
                }
            ),
            12,
        ),
        "camera": obj(
            {
                "projection": {"const": "perspective"},
                "vertical_fov": {"type": "number", "minimum": 20, "maximum": 85},
                "framing": SHORT,
            }
        ),
        "lights": LABELS,
        "environment": SHORT,
        "controls": LABELS,
        "fallback": SHORT,
        "missing": LABELS,
        "animation": obj(
            {
                "trigger": SHORT,
                "target": SHORT,
                "property": SHORT,
                "start": VECTOR,
                "end": VECTOR,
                "reduced_motion": SHORT,
                "cancel": SHORT,
            }
        ),
        "lighting_setup": arr(
            obj(
                {
                    "role": enum("key", "fill"),
                    "position_relative": VECTOR,
                    "intensity_ratio": {"type": "number", "exclusiveMinimum": 0, "maximum": 1},
                }
            ),
            3,
        ),
        "budget": obj(
            {
                "max_triangles": {"type": "integer", "minimum": 1, "maximum": 50000},
                "max_texture_side": {"type": "integer", "minimum": 1, "maximum": 2048},
                "render_on_demand": {"const": True},
            }
        ),
        "evidence": arr(
            obj(
                {
                    "asset": DIGEST,
                    "frame_aspect_ratio": POSITIVE,
                    "role": SHORT,
                    "apparent_foreground_aspect": {"type": ["number", "null"]},
                }
            ),
            8,
            0,
        ),
        "verification": LABELS,
    }
)
DATASET = obj(
    {
        "source": SHORT,
        "unit": SHORT,
        "labels": arr({"type": "string", "minLength": 1, "maxLength": 52}, 16),
        "values": arr({"type": "number", "minimum": -1e12, "maximum": 1e12}, 16),
        "synthetic": {"type": "boolean"},
    },
    ["source", "unit", "labels", "values"],
)


def motion(target="Status indicator", trigger="state.changed", duration_ms=180):
    timeline = {
        "version": "1.0",
        "target": target,
        "trigger": trigger,
        "duration_ms": duration_ms,
        "delay_ms": 0,
        "easing": "ease-out",
        "property": "opacity",
        "keyframes": [{"offset": 0, "value": 0.65}, {"offset": 1, "value": 1}],
        "loop": False,
        "cancel": "Cancel the prior transition on a new event or disconnect.",
        "reduced_motion": "Apply the final state immediately and keep the text label.",
        "pause": "Pause on hidden, minimized or inactive surface.",
    }
    validate_motion(timeline)
    return timeline


def validate_motion(timeline):
    check_schema(timeline, MOTION_SCHEMA)
    offsets = [f["offset"] for f in timeline["keyframes"]]
    if offsets != sorted(set(offsets)) or offsets[0] != 0 or offsets[-1] != 1:
        raise ValueError("Keyframes must increase from 0 to 1.")
    return {"valid": True}


def reactive(query):
    core = any(s in query.lower() for s in ("core", "reactive", "jarvis", "audio", "assistant"))
    trigger = "orchestrator.state_changed" if core else "view.entered"
    result = {"timeline": motion("Core state ring" if core else "Primary content", trigger)}
    if not core:
        variants = [
            ("exit", "Panel", "panel.close_requested", 150, "opacity", 1, 0),
            ("hover", "Action affordance", "control.hover_or_focus", 120, "scale", 0.98, 1),
            ("scroll", "Story frame", "section.entered_viewport", 240, "opacity", 0.6, 1),
            ("chart", "Data series", "verified_dataset.changed", 180, "opacity", 0.75, 1),
            ("product", "Product view", "approved_asset.loaded", 260, "scale", 0.96, 1),
            ("loading", "Pending indicator", "request.started", 120, "opacity", 0.65, 1),
        ]
        for word, target, event, ms, prop, start, end in variants:
            if word in query.lower():
                t = motion(target, event, ms)
                t.update(
                    property=prop, keyframes=[{"offset": 0, "value": start}, {"offset": 1, "value": end}]
                )
                validate_motion(t)
                result["timeline"] = t
                break
    if core:
        result.update(
            states=[
                {"state": state, "event": event, "label": state.replace("_", " "), "cue": STATE_CUES[state]}
                for state, event in STATES.items()
            ],
            inputs={
                "amplitude": "Use normalized RMS from authorized live input only while capturing.",
                "output": "Use output amplitude only while audio plays.",
                "progress": "Use completed/total from verified events only when a total exists.",
            },
            idle="No signal draws a static state label.",
            bindings="Proposed event names. The host maps these to its event bus.",
        )
    return result


def scene(title, assets, settings):
    faces = settings.get("faces", {})
    if set(faces) - {a["name"] for a in assets}:
        raise ValueError("Each face must refer to an inspected asset.")
    textures = [
        {
            "asset": a["sha256"],
            "face": faces.get(a["name"], "unassigned"),
            "mapping": "Preserve original aspect. Align plane UVs to measured corners.",
        }
        for a in assets
    ]
    dims = settings.get("dimensions_mm")
    missing = [
        "Side and top views for silhouette and seams.",
        "Material roughness and lighting reference.",
        "Confirm packaging artwork alignment on a physical sample.",
    ]
    if not dims:
        missing.insert(0, "Physical width, height and depth in millimetres.")
    obj_data = {
        "id": "product",
        "parent": None,
        "geometry": settings.get("geometry", "reference proxy"),
        "position": [0, 0, 0],
        "rotation_degrees": [0, 0, 0],
        "dimensions_mm": dims,
        "material": "Neutral matte proxy pending material confirmation.",
        "textures": textures,
    }
    children = [
        {
            "id": p["id"],
            "parent": p.get("parent", "product"),
            "geometry": p["geometry"],
            "position": p.get("position", [0, 0, 0]),
            "rotation_degrees": p.get("rotation_degrees", [0, 0, 0]),
            "dimensions_mm": p.get("dimensions_mm"),
            "material": p.get("material", "Neutral matte proposal."),
            "textures": [],
        }
        for p in settings.get("parts", [])
    ]
    result = {
        "version": "1.0",
        "kind": "scene specification",
        "title": title[:240],
        "objects": [obj_data, *children],
        "camera": {
            "projection": "perspective",
            "vertical_fov": 35,
            "framing": "Fit measured bounds with ten percent margin.",
        },
        "lights": ["Large diffuse key above and left", "Low-intensity fill opposite the key"],
        "environment": "Neutral seamless backdrop.",
        "controls": [
            "Drag or use arrow keys to orbit",
            "Home resets view",
            "Disable auto-rotation for reduced motion",
        ],
        "lighting_setup": [
            {"role": "key", "position_relative": [-2, 3, 2], "intensity_ratio": 1},
            {"role": "fill", "position_relative": [2, 1, 1], "intensity_ratio": 0.35},
        ],
        "animation": {
            "trigger": "User advances product view",
            "target": "product",
            "property": "rotation_degrees",
            "start": [0, 0, 0],
            "end": [0, 180, 0],
            "reduced_motion": "Select the front or rear view directly.",
            "cancel": "Stop rotation immediately on user input or inactive viewport.",
        },
        "fallback": "Use the approved front image with a text description, or a dimensioned diagram when available.",
        "budget": {"max_triangles": 20000, "max_texture_side": 1024, "render_on_demand": True},
        "missing": missing,
        "evidence": [
            {
                "asset": a["sha256"],
                "frame_aspect_ratio": round(a["width"] / a["height"], 5),
                "role": faces.get(a["name"], "unassigned"),
                "apparent_foreground_aspect": a.get("foreground_estimate", {}).get("apparent_aspect"),
            }
            for a in assets
            if a.get("width") and a.get("height")
        ],
        "verification": [
            "Compare the silhouette with calibrated orthogonal views.",
            "Check seams and texture alignment.",
            "Profile geometry and texture memory on target hardware.",
        ],
    }
    validate_scene(result)
    return result


def validate_scene(result):
    check_schema(result, SCENE_SCHEMA)
    known = set()
    for item in result["objects"]:
        if item["id"] in known or item["parent"] is not None and item["parent"] not in known:
            raise ValueError("Use unique nodes with parents preceding their children.")
        known.add(item["id"])
    return {"valid": True}


def hub(document, source="caller", unit=None):
    parsed = Visual.parse(json.dumps(document, allow_nan=False))
    if set(document) - {"kind", "labels", "title", "values", "links", "explanation"}:
        raise ValueError("Unsupported Visual Hub fields.")
    return {
        "schema_version": "jarvis.visual/1",
        "document": document,
        "data_sources": [source],
        "unit": unit,
        "elements": list(parsed.labels),
        "layout": "Host chart axis" if parsed.kind == "chart" else "Host node layout",
        "styling": "Use host text and connector styles.",
        "interaction_controls": ["Pan", "Zoom", "Fit"],
        "accessibility_description": parsed.explanation
        or f"{parsed.title} with {len(parsed.labels)} labeled elements.",
        "resource_references": [],
        "validation_status": "validated",
        "known_limitations": ["Screen-reader behavior requires a renderer test."],
    }


def dashboard(dataset, verified):
    if not dataset:
        return {
            "state": "empty",
            "metrics": [],
            "instruction": "Connect a named dataset with labels, values and units.",
        }
    check_schema(dataset, DATASET)
    synthetic = dataset.get("synthetic", False)
    status = (
        "synthetic demonstration"
        if synthetic
        else "host-verified source"
        if dataset["source"] in verified
        else "caller-supplied; verification pending"
    )
    doc = {
        "kind": "chart",
        "title": f"{dataset['unit']} by category"[:100],
        "labels": dataset["labels"],
        "values": dataset["values"],
        "explanation": f"{status}. Source: {dataset['source']}. Units: {dataset['unit']}.",
    }
    return {
        "state": "ready",
        "provenance": status,
        "chart": hub(doc, dataset["source"], dataset["unit"]),
        "metric_hierarchy": ["Dataset scope and units", "Category comparison", "Exact value table"],
        "interaction": "Filter by category and keep the accessible table synchronized.",
        "states": {
            "empty": "Request a source",
            "loading": "Report a pending data read",
            "error": "Show the source error and retry action",
        },
    }


def layout(brief, profile, mode):
    _, _, action, default_pages, composition, *_ = PROFILES[profile]
    approved = {s["page"]: s["body"] for s in brief.get("content", [])}
    labels = brief.get("pages") or list(approved) or default_pages
    if set(approved) - set(labels):
        raise ValueError("Every approved content block needs a matching page.")
    profiles = {
        "catalog": [
            "Scan the available variants and select one to inspect.",
            "Compare the selected variant and available options.",
            "Place verified materials or ingredients beside the original product image.",
            "Explain availability, delivery and the next ordering step.",
        ],
        "service": [
            "Compare service scope and eligibility.",
            "Select an available time.",
            "Review the service, date and contact details.",
            "Display the actual booking outcome and reference.",
        ],
        "portfolio": [
            "Scan selected works by medium or theme.",
            "Inspect the work, the creator's role and the process.",
            "Describe the practice using approved biography material.",
            "Choose an available contact method.",
        ],
        "operations": [
            "Inspect the current scope and data sources.",
            "Trace changes through verified events.",
            "Read the evidence for one selected record.",
            "Manage preferences and permissions.",
        ],
        "learning": [
            "Identify the learning objective and prerequisites.",
            "Follow the worked example in sequence.",
            "Attempt the task and request feedback.",
            "Review the explanation and revisit a difficult step.",
        ],
    }
    purposes = profiles.get(
        profile,
        [
            brief["purpose"],
            "Inspect the core example and supporting details.",
            "Review the source material and constraints.",
            "Choose the next action and review its outcome.",
        ],
    )
    pages = [
        {
            "id": f"screen-{i}",
            "title": label,
            "landmark": "main",
            "order": i,
            "purpose": approved.get(label, purposes[min(i - 1, len(purposes) - 1)]),
            "content_status": "client-supplied" if label in approved else "proposed screen purpose",
        }
        for i, label in enumerate(labels, 1)
    ]
    component = lambda name, role, states: {
        "name": name,
        "role": role,
        "states": states,
        "tokens": {"surface": "surface", "label": "text", "focus": "focus"},
        "keyboard": "Use native keyboard behavior with a visible focus ring.",
    }
    components = [
        component("Primary action", "button", ["default", "hover", "focus", "pressed", "disabled", "busy"]),
        component("Navigation", "navigation", ["default", "current", "focus"]),
        component("Status feedback", "status", ["idle", "loading", "empty", "success", "error"]),
    ]
    if mode == "app" or profile in ("service", "assistant", "operations"):
        components.append(
            component("Labeled input", "textbox", ["default", "focus", "invalid", "disabled", "filled"])
        )
    result = {
        "pages": pages,
        "navigation": [p["id"] for p in pages],
        "primary_action": brief.get("primary_action", action),
        "composition": composition,
        "journey": brief.get("journey") or labels,
        "components": components,
        "responsive": [
            {"min_width": 0, "columns": 1, "navigation": "In-flow disclosure", "order": "document"},
            {"min_width": 640, "columns": 2, "navigation": "Visible links", "order": "document"},
            {"min_width": 1024, "columns": 12, "navigation": "Persistent index", "order": "document"},
        ],
        "wireframe": ["Navigation", labels[0], action, *labels[1:]],
        "states": {
            "empty": "Explain the first action.",
            "loading": "Use verified pending events.",
            "error": "Keep user input and offer recovery.",
            "success": "Name the completed action.",
        },
        "validation_experiment": {
            "hypothesis": f"The intended audience can complete '{action}' using the proposed order.",
            "task": action,
            "observe": [
                "First action",
                "Completion without assistance",
                "Wrong turns",
                "Recovery after error",
            ],
            "evidence_status": "Proposed study; participant results unavailable.",
        },
    }
    if mode == "app" and profile == "assistant":
        result["runtime_states"] = STATES
    result["requirement_checks"] = []
    for requirement in brief["requirements"]:
        words = {w.lower().strip(".,;:") for w in requirement.split() if len(w) > 3}
        scored = [
            (len(words & set((p["title"] + " " + approved.get(p["title"], "")).lower().split())), p["id"])
            for p in pages
        ]
        score, screen = max(scored)
        result["requirement_checks"].append(
            {
                "requirement": requirement,
                "candidate_screen": screen if score else None,
                "status": "candidate for review" if score else "unmapped",
                "verification": "Confirm the behavior and supporting evidence in the implemented screen.",
            }
        )
    return result


def validate_layout(spec):
    sizes = [r["min_width"] for r in spec["responsive"]]
    if (
        any(type(s) is not int or not 0 <= s <= 8192 for s in sizes)
        or sizes != sorted(set(sizes))
        or not sizes
        or sizes[0] != 0
        or any(type(r["columns"]) is not int or not 1 <= r["columns"] <= 24 for r in spec["responsive"])
    ):
        raise ValueError("Invalid responsive layout.")
    ids = [p["id"] for p in spec["pages"]]
    if (
        not ids
        or len(set(ids)) != len(ids)
        or ids != spec["navigation"]
        or any(
            not isinstance(p["title"], str)
            or not p["title"].strip()
            or not isinstance(p["purpose"], str)
            or p["order"] != i
            for i, p in enumerate(spec["pages"], 1)
        )
    ):
        raise ValueError("Screen identities and navigation must agree.")
    for c in spec["components"]:
        if c["role"] in ("button", "textbox") and "focus" not in c["states"]:
            raise ValueError("Interactive components need a focus state.")
    return {"valid": True, "screens": len(ids)}


def slides(brief):
    titles = brief.get("pages") or ["Question", "Evidence", "Interpretation", "Decision"]
    return [
        {
            "order": i,
            "title": t,
            "layout": "Title and central proposition"
            if i == 1
            else "One claim with adjacent source or illustration",
            "content": brief["purpose"] if i == 1 else f"Supply approved material for {t}.",
            "visual": "Place verified figures beside their unit and source."
            if "evidence" in t.lower()
            else "Use approved project imagery when available.",
            "speaker_note": "State the decision or question."
            if i == 1
            else "Explain the link to the preceding slide and cite the evidence.",
        }
        for i, t in enumerate(titles, 1)
    ]
