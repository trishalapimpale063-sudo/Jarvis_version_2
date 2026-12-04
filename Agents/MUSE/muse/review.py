"""Review declared properties, preserving the boundary between evidence and proposed tests."""

import copy
import hashlib
import json

from .assets import issue
from .contracts import arr, check_schema, obj
from .system import COLOR, POSITIVE, SHORT, contrast

BOOL = {"type": "boolean"}
PAIR = obj(
    {"foreground": COLOR, "background": COLOR, "font_px": POSITIVE, "bold": BOOL},
    ["foreground", "background", "font_px"],
)
ELEMENT = obj(
    {
        "label": SHORT,
        "text": PAIR,
        "interactive": BOOL,
        "keyboard": BOOL,
        "focus_visible": BOOL,
        "accessible_name": {"type": "string", "maxLength": 240},
        "target_width": POSITIVE,
        "target_height": POSITIVE,
        "color_only": BOOL,
    },
    ["label"],
)
MANUAL = [
    "Traverse the rendered controls by keyboard and check focus order and visibility.",
    "Check accessible names, announcements and reading order with assistive technology.",
    "Test zoom, narrow widths, localization, pointer spacing exceptions and reduced motion in the target renderer.",
]


def accessibility(elements):
    check_schema(elements, arr(ELEMENT, 64, 0))
    findings = []
    checks = []
    for el in elements:
        name = el["label"]
        if "text" in el:
            pair = el["text"]
            ratio = contrast(pair["foreground"], pair["background"])
            large = pair["font_px"] >= 24 or (pair.get("bold", False) and pair["font_px"] >= 14 * 96 / 72)
            minimum = 3 if large else 4.5
            checks.append({"label": name, "ratio": ratio, "minimum": minimum, "passed": ratio >= minimum})
            if ratio < minimum:
                findings.append(
                    issue(
                        name,
                        "Declared text contrast falls below the threshold.",
                        f"{ratio:.5f}:1, required {minimum}:1.",
                        "high",
                        "Readers may miss the text.",
                        "Change the foreground or surface token.",
                        "Recalculate the unrounded ratio and inspect actual rendering.",
                    )
                )
        if el.get("interactive"):
            for key, title, fix in (
                (
                    "keyboard",
                    "Keyboard activation is disabled.",
                    "Use a native button or add equivalent keyboard operation.",
                ),
                (
                    "focus_visible",
                    "Visible focus is disabled.",
                    "Provide a distinct focus-visible indicator.",
                ),
            ):
                if el.get(key) is False:
                    findings.append(
                        issue(
                            name,
                            title,
                            f"Input declares {key}=false.",
                            "high",
                            "Keyboard users may lose access to this action.",
                            fix,
                            "Navigate and activate this control using only a keyboard.",
                            "declared behavior",
                        )
                    )
            if el.get("accessible_name") == "":
                findings.append(
                    issue(
                        name,
                        "Accessible name is empty.",
                        "Input provides an empty name.",
                        "high",
                        "The action may be unidentified.",
                        "Associate a visible label.",
                        "Inspect the accessibility tree.",
                        "declared behavior",
                    )
                )
            if min(el.get("target_width", 24), el.get("target_height", 24)) < 24:
                findings.append(
                    issue(
                        name,
                        "Target smaller than 24 CSS px on one axis.",
                        "Declared target dimensions.",
                        "review",
                        "Adjacent targets may be difficult to select.",
                        "Increase the target area or document a spacing exception.",
                        "Measure spacing and test applicable WCAG 2.5.8 exceptions.",
                    )
                )
        if el.get("color_only"):
            findings.append(
                issue(
                    name,
                    "Meaning is conveyed through color alone.",
                    "Input declares color_only=true.",
                    "high",
                    "State may be indistinguishable.",
                    "Add a label or a distinct shape.",
                    "Inspect each state in monochrome.",
                    "declared behavior",
                )
            )
    return {
        "findings": findings,
        "contrast_checks": checks,
        "manual": MANUAL,
        "standard": "WCAG 2.2; scoped criteria only",
    }


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def revise(approved, path, value, feedback):
    """Replace a single existing leaf, addressed by an explicit JSON path, then validate the package."""
    from .workflow import validate_package

    validate_package(approved)
    if (
        not isinstance(path, list)
        or not 2 <= len(path) <= 8
        or path[0] not in ("tokens", "layout", "branding", "motion", "slides", "direction")
    ):
        raise ValueError("Choose a supported existing design field.")
    result = copy.deepcopy(approved)
    parent = result
    for part in path[:-1]:
        if type(parent) is list and (type(part) is not int or not 0 <= part < len(parent)):
            raise ValueError("Invalid revision index.")
        parent = parent[part]
    key = path[-1]
    if type(parent) is list and (type(key) is not int or not 0 <= key < len(parent)):
        raise ValueError("Invalid revision index.")
    before = parent[key]
    if type(value) != type(before) or type(value) not in (str, int, float, bool):
        raise ValueError("Replace an existing scalar with the same type.")
    if isinstance(value, str) and (not value.strip() or len(value) > 500):
        raise ValueError("Revised text must contain 1–500 characters.")
    parent[key] = value
    validate_package(result)
    return {
        "design": result,
        "revision": {
            "path": path,
            "before": before,
            "after": value,
            "feedback": feedback,
            "parent_hash": fingerprint(approved),
            "design_hash": fingerprint(result),
        },
    }
