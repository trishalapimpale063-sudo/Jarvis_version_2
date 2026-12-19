"""Shared label, role and geometry matching for Skydive and the desktop reader.

Coordinates stay in physical desktop pixels, including negative monitor origins.
An ambiguous request must never be resolved by enumeration order.
"""
from dataclasses import dataclass
import math
import re
import unicodedata


_ROLES = {
    "button": {"Button", "SplitButton"}, "link": {"Hyperlink"}, "tab": {"TabItem"},
    "field": {"Edit", "ComboBox"}, "text box": {"Edit"}, "box": {"Edit", "ComboBox"},
    "checkbox": {"CheckBox"}, "check box": {"CheckBox"}, "switch": {"Button", "CheckBox"},
    "radio button": {"RadioButton"}, "menu item": {"MenuItem"}, "list item": {"ListItem"},
    "dropdown": {"ComboBox"}, "heading": {"Header", "HeaderItem", "Text"},
}
_ROLE = re.compile(r"\s+(" + "|".join(sorted(_ROLES, key=len, reverse=True)) + r")$", re.I)
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1}
_SIDE = r"(?:top|bottom|left|right)(?:most)?"
_POSITION = rf"{_SIDE}(?:[\s-]+{_SIDE})?"
_BEFORE = re.compile(rf"^({_POSITION}|first|second|third|fourth|fifth|last|\d{{1,2}}(?:st|nd|rd|th))\s+", re.I)
_AFTER = re.compile(rf"\s+(?:on|at|in|to)\s+(?:the\s+)?({_POSITION})(?:\s+(?:corner|side))?$", re.I)
_ANCHOR = re.compile(r"\s+(below|under|above|near|beside|next to|to the left of|to the right of)\s+(?:the\s+)?(.+)$", re.I)
_NEGATIVE = re.compile(r"\b(?:never|not|no|without|don't|don t|cancel|disable|deny)\b")
_KEY = re.compile(r"(?:\s+|\t)\(?(?:(?:ctrl|cmd|shift|alt|win)\s*\+\s*)+[\w+,-]+\)?$", re.I)


def key(text):
    text = unicodedata.normalize("NFKC", text or "").casefold().replace("−", "-")
    text = _KEY.sub("", text.strip())
    text = re.sub(r"\s*\(&\w\)$", "", text)
    # Keep meaningful operators and decimal places, e.g. C++, Zoom − and v1.2.
    text = re.sub(r"(?<=\d)\.(?=\d)", " decimal ", text)
    text = re.sub(r"(?<=\w)-(?=[a-z])", " ", text)
    return " ".join(re.findall(r"[^\W_]+|[+%#−-]", text, re.UNICODE))


@dataclass(frozen=True)
class Request:
    label: str
    role: str = ""
    side: str = ""
    order: int = 0
    relation: str = ""
    anchor: str = ""


def parse(description):
    text = " ".join(description.split()).strip(" .?!")
    text = re.sub(r"^(?:the|my)\s+", "", text, flags=re.I)
    if len(text) >= 2 and text[0] in '"“' and text[-1] in '"”':
        return Request(key(text[1:-1]))
    rel = _ANCHOR.search(text)
    if rel:
        text = text[:rel.start()]
    after = _AFTER.search(text)
    side = after[1] if after else ""
    if after:
        text = text[:after.start()]
    before = _BEFORE.search(text)
    order = 0
    if before:
        part = before[1].lower()
        text = text[before.end():]
        if part in _ORD:
            order = _ORD[part]
        elif part[0].isdigit():
            order = max(1, int(part[:-2]))
        else:
            side = part
    role = _ROLE.search(text)
    if role:
        text = text[:role.start()]
    return Request(key(text), role[1].lower() if role else "", side.lower().replace("most", "").replace("-", " "),
                   order, rel[1].lower() if rel else "", key(rel[2]) if rel else "")


def center(item):
    l, t, r, b = item.rect
    return (l + r) / 2, (t + b) / 2


def has_role(item, role):
    role = role.strip().casefold()
    return (not role or item.role.casefold() == role or item.role in _ROLES.get(role, ())
            or role == "label" and item.role == "Text")


def label_score(wanted, label):
    """No character-distance matching for actions. One digit or sign can change the target."""
    name = key(label)
    if not name or not wanted:
        return 0
    if name == wanted:
        return 2
    if (" " + wanted + " " not in " " + name + " " or _NEGATIVE.search(name)
            or re.findall(r"\d+|[+%#-]", name) != re.findall(r"\d+|[+%#-]", wanted)):
        return 0
    return 1


def _near(items, anchor, relation):
    ax, ay = center(anchor)
    scores = []
    for item in items:
        if item is anchor:
            continue
        x, y = center(item)
        dx, dy = x - ax, y - ay
        if relation in ("above", "below", "under"):
            if (dy if relation != "above" else -dy) <= 3 or abs(dx) > max(60, abs(dy)):
                continue
            dx *= 2
        elif relation in ("to the left of", "to the right of"):
            if (dx if relation == "to the right of" else -dx) <= 3 or abs(dy) > max(36, abs(dx)):
                continue
            dy *= 2
        scores.append((math.hypot(dx, dy), item))
    closest = min((d for d, _ in scores), default=0)
    return [item for d, item in scores if d <= closest + max(5, closest * .06)]


def _by_position(items, req):
    if req.order:
        rows = []
        for item in sorted(items, key=lambda c: center(c)[1]):
            if not rows or center(item)[1] - center(rows[-1][0])[1] > 9:
                rows.append([])
            rows[-1].append(item)
        ordered = [c for row in rows for c in sorted(row, key=lambda c: center(c)[0])]
        if len(ordered) < abs(req.order):
            return []
        chosen = ordered[req.order - 1 if req.order > 0 else -1]
        items = [c for c in ordered if math.dist(center(c), center(chosen)) < 4]
    for side in req.side.split():
        if not items:
            break
        axis = 0 if side in ("left", "right") else 1
        extreme = min if side in ("top", "left") else max
        edge = extreme(center(c)[axis] for c in items)
        items = [c for c in items if abs(center(c)[axis] - edge) <= 9]
    return items


def match(request, controls, *, strict=False):
    """Return every equally plausible candidate. Consumers must resolve ties explicitly."""
    items = [c for c in controls if getattr(c, "enabled", True) and c.name
             and c.rect[0] < c.rect[2] and c.rect[1] < c.rect[3]]
    if request.role:
        eligible = [c for c in items if c.role in _ROLES[request.role]]
    else:
        eligible = items
    scores = [(label_score(request.label, c.name), c) for c in eligible]
    best = max((score for score, _ in scores), default=0)
    if best < (2 if strict else 1):
        return []
    matches = [c for score, c in scores if score == best]
    if not request.role and len(matches) > 1:
        # Count the text inside a button only once, before interpreting "second" or "last".
        parents = [c for c in matches if c.role not in {"Text", "Document", "ScreenText"}]
        if parents:
            matches = [c for c in matches if c.role != "Text" or not any(
                p.rect[0] <= center(c)[0] < p.rect[2] and p.rect[1] <= center(c)[1] < p.rect[3]
                for p in parents)]
    if request.relation:
        anchors = [c for c in items if key(c.name) == request.anchor]
        if len(anchors) != 1:
            return []
        matches = _near(matches, anchors[0], request.relation)
    return _by_position(matches, request)


def ordered(items):
    return sorted(items, key=lambda c: (round(center(c)[1] / 10), center(c)[0]))
