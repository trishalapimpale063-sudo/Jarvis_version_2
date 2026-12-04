"""Deterministic colour, typography and design-token operations. All dimensions use CSS pixels."""

import colorsys
import math
import re

from .contracts import arr, check_schema, obj

HEX = {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"}
COLOR = {"type": "string", "pattern": "^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"}
SHORT = {"type": "string", "minLength": 1, "maxLength": 240}
LABELS = arr(SHORT, 32, 0)
NUMBER = {"type": "number", "minimum": 0, "maximum": 4096}
POSITIVE = {"type": "number", "exclusiveMinimum": 0, "maximum": 4096}
RGB = arr({"type": "integer", "minimum": 0, "maximum": 255}, 3, 3)
HSL = {
    "type": "array",
    "prefixItems": [
        {"type": "number", "minimum": 0, "maximum": 360},
        *[{"type": "number", "minimum": 0, "maximum": 100}] * 2,
    ],
    "minItems": 3,
    "maxItems": 3,
}
INPUT_COLOR = {"oneOf": [obj({"hex": COLOR}), obj({"rgb": RGB}), obj({"hsl": HSL})]}


def rgb(value):
    if not isinstance(value, str) or not re.fullmatch(COLOR["pattern"], value):
        raise ValueError("Use a three- or six-digit HEX color.")
    digits = value[1:]
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    return tuple(bytes.fromhex(digits))


def hex_color(channels):
    return "#" + bytes(channels).hex().upper()


def from_hsl(h, s, l):
    return tuple(round(v * 255) for v in colorsys.hls_to_rgb(h / 360, l / 100, s / 100))


def convert(color):
    check_schema(color, INPUT_COLOR)
    channels = rgb(color["hex"]) if "hex" in color else color.get("rgb")
    if channels is None:
        channels = from_hsl(*color["hsl"])
    h, l, s = colorsys.rgb_to_hls(*(n / 255 for n in channels))
    return {
        "hex": hex_color(channels),
        "rgb": list(channels),
        "hsl": [round(h * 360, 4), round(s * 100, 4), round(l * 100, 4)],
    }


def luminance(color):
    def linear(channel):
        v = channel / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return sum(w * linear(c) for w, c in zip((0.2126, 0.7152, 0.0722), rgb(color)))


def contrast(foreground, background):
    light, dark = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def palette(primary, scheme="analogous"):
    h, s, l = convert({"hex": primary})["hsl"]
    offsets = {"analogous": (-30, 30), "complementary": (180, 0), "monochromatic": (0, 0)}[scheme]
    tones = (l, l) if scheme == "analogous" else (max(12, l * 0.72), min(88, l + 22))
    return [
        hex_color(rgb(primary)),
        *(hex_color(from_hsl((h + d) % 360, s, tone)) for d, tone in zip(offsets, tones)),
    ]


def typography(base=16, ratio=1.25, editorial=False):
    if not 12 <= base <= 28 or not 1.05 <= ratio <= 1.6:
        raise ValueError("Base must be 12–28 px and scale ratio 1.05–1.6.")
    return {
        "family": "system-ui, sans-serif",
        "display": "Georgia, serif" if editorial else "system-ui, sans-serif",
        "sizes": {
            key: round(base * ratio**n, 2)
            for key, n in zip(("caption", "body", "lead", "h3", "h2", "h1"), range(-1, 5))
        },
        "weight": {"body": 400, "heading": 700},
        "leading": {"body": 1.55, "heading": 1.12},
        "tracking_em": {"body": 0, "heading": -0.015},
        "measure_ch": 65,
        "fallback_policy": "Use installed system fonts. Verify glyph coverage for the publication language.",
    }


def spacing(unit=4):
    if type(unit) is not int or not 2 <= unit <= 12:
        raise ValueError("Use a spacing unit of 2–12 px.")
    return [unit * i for i in (1, 2, 3, 4, 6, 8, 12, 16)]


def tokens(primary="#285B52", theme="light", editorial=False):
    primary = hex_color(rgb(primary))
    bg, surface, text = {
        "light": ("#F9F8F4", "#FFFFFF", "#202522"),
        "dark": ("#151B19", "#222925", "#F6F8F5"),
        "high-contrast": ("#000000", "#000000", "#FFFFFF"),
    }[theme]
    on_primary = max(("#000000", "#FFFFFF"), key=lambda c: contrast(c, primary))
    return {
        "version": "1.0",
        "theme": theme,
        "color": {
            "primary": primary,
            "on_primary": on_primary,
            "secondary": palette(primary)[1],
            "background": bg,
            "surface": surface,
            "text": text,
            "focus": text,
            "success": "#197949" if theme == "light" else "#8CE4AD",
            "warning": "#865900" if theme == "light" else "#FFD576",
            "error": "#AE3131" if theme == "light" else "#FFA7A4",
        },
        "type": typography(editorial=editorial),
        "space": spacing(),
        "border": {"width": 1, "radius": 6},
        "elevation": {"rest": "none", "raised": "0 2px 8px #0002"},
        "motion": {"fast_ms": 120, "normal_ms": 200, "easing": "ease-out", "reduced_ms": 0},
        "breakpoints": {"compact": 0, "medium": 640, "wide": 1024},
    }


def validate_tokens(t):
    reference = tokens()

    def shape(value, sample):
        if isinstance(sample, dict):
            if type(value) is not dict or set(value) != set(sample):
                raise ValueError("Token groups and roles must match version 1.0.")
            for k in sample:
                shape(value[k], sample[k])
        elif isinstance(sample, list):
            if type(value) is not list or len(value) != len(sample):
                raise ValueError("Invalid spacing scale.")
            for item in value:
                shape(item, sample[0])
        elif type(sample) in (int, float):
            if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 4096:
                raise ValueError("Invalid numeric token.")
        elif not isinstance(value, str) or len(value) > 160:
            raise ValueError("Invalid text token.")

    shape(t, reference)
    if t["version"] != "1.0" or t["theme"] not in ("light", "dark", "high-contrast"):
        raise ValueError("Unknown token version or theme.")
    colors = t["color"]
    for value in colors.values():
        rgb(value)
    for a, b in (("text", "background"), ("text", "surface"), ("on_primary", "primary")):
        if contrast(colors[a], colors[b]) < 4.5:
            raise ValueError(f"Insufficient text contrast for {a} on {b}.")
    for scale in (
        t["space"],
        [t["type"]["sizes"][k] for k in reference["type"]["sizes"]],
        [t["breakpoints"][k] for k in reference["breakpoints"]],
    ):
        if list(scale) != sorted(set(scale)) or min(scale) < 0:
            raise ValueError("Scales must be nonnegative and strictly increasing.")
    if (
        t["space"][0] <= 0
        or t["type"]["sizes"]["caption"] <= 0
        or t["breakpoints"]["compact"] != 0
        or t["motion"]["reduced_ms"] != 0
    ):
        raise ValueError("Invalid compact layout, reduced motion or minimum size.")
    if any(v < 0 for v in t["border"].values()) or any(
        t["motion"][k] < 0 or t["motion"][k] > 1000 for k in ("fast_ms", "normal_ms")
    ):
        raise ValueError("Use nonnegative borders and motion durations up to 1000 ms.")
    if (
        any(not 1 <= v <= 2.5 for v in t["type"]["leading"].values())
        or not 30 <= t["type"]["measure_ch"] <= 100
    ):
        raise ValueError("Invalid reading measure or line heights.")
    if any(type(v) is not int or not 100 <= v <= 900 for v in t["type"]["weight"].values()):
        raise ValueError("Font weight must be in the range 100–900.")
    return {
        "valid": True,
        "checks": ["required semantic roles", "three text pairs", "ordered scales", "zero reduced motion"],
    }


def css_variables(t):
    validate_tokens(t)
    # Only normalized colors and checked numeric values enter generated CSS.
    colors = [f"  --{k.replace('_', '-')}: {hex_color(rgb(v))};" for k, v in t["color"].items()]
    sizes = [f"  --size-{k}: {v}px;" for k, v in t["type"]["sizes"].items()]
    spaces = [f"  --space-{i}: {v}px;" for i, v in enumerate(t["space"], 1)]
    extra = [
        f"  --corner-radius: {t['border']['radius']}px;",
        f"  --reading-measure: {t['type']['measure_ch']}ch;",
        f"  --body-leading: {t['type']['leading']['body']};",
    ]
    return ":root {\n" + "\n".join(colors + sizes + spaces + extra) + "\n}\n"
