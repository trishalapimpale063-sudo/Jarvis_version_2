"""Freefall's local navigation grammar, adapted to window-scoped Windows UI Automation.

Adapted from walidboulanouar/freefall src/freefall/instant.py (MIT).
Copyright (c) 2026 Freefall contributors. See third_party/Freefall/LICENSE.
No raw keystrokes or screen coordinates. A match still needs review before dispatch.
"""
from dataclasses import dataclass
from math import isfinite
import re
from time import monotonic


REPEAT_WINDOW_S = 15.0
# Express distance in viewports so scrolling scales with the size of the selected app.
PAGE_FRACTION = .85
STEP_FRACTION = .10
_NUM = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_SCROLL = re.compile(
    r"scroll (up|down)(?: (?:by )?(\d{1,3})(?: (?:times|notches|steps|lines))?"
    r"| (a (?:little )?bit|a little|a lot|more))?")
_PAGE = re.compile(
    r"(?:scroll|go|move) (up|down) (?:by )?"
    r"(?:(half)(?: a| of a)?|(a|one|two|three|four|five|\d{1,2})(?: full| whole| entire)?) (?:page|screen)s?")
_TAB = re.compile(r"(?:(?:go|switch) to )?(?:the )?(next|previous|prev) tab")
_REPEAT = re.compile(r"again|once more|one more time|keep (?:going|scrolling)|scroll more|more"
                     r"|((?:a )?(?:little|tiny|bit|wee)(?: bit)? more)")
_MORE_PAGE = re.compile(r"(?:another|one more|next) (?:full )?(?:page|screen)|another(?: one)?")


class Unavailable(ValueError):
    """Recognized request that cannot safely be completed in the current state."""


@dataclass(frozen=True)
class Intent:
    kind: str
    amount: float
    # A repeat is pinned to the last successfully scrolled pane.
    target: tuple = ()

    @property
    def caption(self):
        if self.kind == "tab":
            return "Next tab" if self.amount > 0 else "Previous tab"
        if self.kind == "zoom":
            return "Zoom in" if self.amount > 0 else "Zoom out"
        way = "down" if self.amount > 0 else "up"
        return f"Scroll {way} by {abs(self.amount):.0%} of a page"


@dataclass(frozen=True)
class RecentScroll:
    intent: Intent
    identity: tuple
    completed: float


def match(text, recent=None, *, now=None):
    """Recognize complete navigation phrases only. All other requests retain their existing route."""
    line = " ".join(text.casefold().split()).strip(" .?!")
    line = re.sub(r"^(?:(?:please|can you|could you|would you)[, ]+)+", "", line)
    line = re.sub(r",? (?:please|for me)$", "", line)
    if tab := _TAB.fullmatch(line):
        return Intent("tab", 1 if tab[1] == "next" else -1)
    if line in ("zoom in", "zoom out"):
        return Intent("zoom", 1 if line == "zoom in" else -1)
    if line in ("page down", "page up"):
        return Intent("scroll", PAGE_FRACTION if line == "page down" else -PAGE_FRACTION)
    if m := _PAGE.fullmatch(line):
        pages = .5 if m[2] else _NUM.get(m[3]) or int(m[3])
        if not 0 < pages <= 10:
            raise Unavailable("Choose a distance from half a page to ten pages.")
        return Intent("scroll", pages * PAGE_FRACTION * (1 if m[1] == "down" else -1))
    if m := _SCROLL.fullmatch(line):
        units = int(m[2]) if m[2] else {None: 3, "more": 3, "a lot": 8}.get(m[3], 1)
        if not 1 <= units <= 30:
            raise Unavailable("Choose between 1 and 30 scroll steps.")
        return Intent("scroll", units * STEP_FRACTION * (1 if m[1] == "down" else -1))
    repeat = _REPEAT.fullmatch(line)
    if repeat or _MORE_PAGE.fullmatch(line):
        clock = monotonic() if now is None else now
        if (not recent or not recent.identity or recent.intent.kind != "scroll"
                or not 0 <= clock - recent.completed <= REPEAT_WINDOW_S):
            raise Unavailable("Complete a scroll in this window first. Follow-ups work for 15 seconds.")
        amount = recent.intent.amount
        if not repeat:
            amount = PAGE_FRACTION if amount > 0 else -PAGE_FRACTION
        elif repeat[1]:
            amount /= 2
        return Intent("scroll", amount, recent.identity)


@dataclass(frozen=True)
class Position:
    """Snapshot for review and revalidation. All numbers use the control's own units."""
    pattern: str
    value: float
    minimum: float
    maximum: float
    increment: float

    def destination(self, intent):
        if (not all(isfinite(x) for x in (self.value, self.minimum, self.maximum, self.increment, intent.amount))
                or not self.minimum <= self.value <= self.maximum or self.increment <= 0):
            raise Unavailable("This app did not expose a usable navigation range.")
        end = self.value + self.increment * intent.amount
        if self.pattern == "bar":
            end = self.value + (1 if intent.amount > 0 else -1) * max(1, round(abs(end - self.value)))
        end = max(self.minimum, min(self.maximum, end))
        if end == self.value:
            raise Unavailable("Already at the limit in that direction.")
        return end


def choose(intent, controls):
    """Use one unambiguous target. Repeated calls at approval must identify the same live target."""
    if intent.kind == "tab":
        tabs = [c for c in controls if c.role == "TabItem" and c.group]
        selected = [c for c in tabs if c.selected]
        if len(selected) != 1:
            raise Unavailable("I need one visible tab strip with a selected tab. Try the tab’s name.")
        tabs = [c for c in tabs if c.group == selected[0].group]
        if len(tabs) < 2 or any(c.selected is None for c in tabs):
            raise Unavailable("I can’t read the neighboring tab. Try its name.")
        target = tabs[(tabs.index(selected[0]) + int(intent.amount)) % len(tabs)]
        if not target.name:
            raise Unavailable("The adjacent tab is private or unavailable.")
        return target
    if intent.kind == "scroll":
        candidates = [c for c in controls if c.position and c.position.pattern in {"scroll", "bar"}]
        if intent.target:
            candidates = [c for c in candidates if c.identity == intent.target]
        # Deduplicate scroll bars inside their own pane. A separate pane is ambiguous.
        panes = [c for c in candidates if c.position.pattern == "scroll"]
        def covered(bar):
            x, y, right, bottom = bar.rect
            return any(l <= x and t <= y and r >= right and b >= bottom
                       for l, t, r, b in (pane.rect for pane in panes))
        candidates = panes + [c for c in candidates if c.position.pattern == "bar" and not covered(c)]
    elif intent.kind == "zoom":
        candidates = [c for c in controls if c.position and c.position.pattern == "zoom"]
        if not candidates:
            candidates = [c for c in controls if c.role == "Button" and not c.position
                          and c.name.casefold() == intent.caption.casefold()]
    else:
        raise Unavailable("Unknown navigation command.")
    if not candidates:
        raise Unavailable("This app doesn’t expose a compatible scroll area." if intent.kind == "scroll"
                          else "Open the app’s zoom controls and try again.")
    if len(candidates) != 1:
        raise Unavailable("Multiple controls match. Choose the intended control manually.")
    chosen = candidates[0]
    if chosen.position:
        chosen.position.destination(intent)
    return chosen
