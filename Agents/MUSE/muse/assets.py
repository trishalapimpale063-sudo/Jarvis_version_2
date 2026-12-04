"""Inspect authorized in-memory snapshots. Originals are never rewritten or opened by path."""

import hashlib
import io
import re
import struct
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import PurePath

from .schemas import Status, TaskError, strict_json
from .system import contrast, hex_color

MAX_BYTES = 6 * 1024 * 1024
MAX_PIXELS = 8_000_000
MAX_FILES = 8
SVG_NS = "http://www.w3.org/2000/svg"
TAGS = {
    "svg",
    "g",
    "title",
    "desc",
    "text",
    "rect",
    "circle",
    "ellipse",
    "line",
    "polyline",
    "polygon",
    "path",
}
ATTRS = {
    "width",
    "height",
    "viewBox",
    "x",
    "y",
    "x1",
    "x2",
    "y1",
    "y2",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "fill",
    "stroke",
    "stroke-width",
    "d",
    "points",
    "opacity",
}
SCALAR = r"-?(?:\d{1,6}(?:\.\d{1,6})?|\.\d{1,6})"


def sanitize_svg(raw):
    if len(raw) > 256_000:
        raise ValueError("SVG exceeds 256 KB.")
    text = raw.decode("utf-8-sig")
    if "<!" in text or "<?" in text.lstrip().removeprefix('<?xml version="1.0"?>'):
        raise ValueError("SVG declarations and processing instructions are restricted.")
    root = ET.fromstring(text)
    if root.tag not in ("svg", "{" + SVG_NS + "}svg"):
        raise ValueError("Expected an SVG root.")
    nodes = list(root.iter())
    if len(nodes) > 2000:
        raise ValueError("SVG exceeds 2000 nodes.")
    for node in nodes:
        tag = node.tag.removeprefix("{" + SVG_NS + "}")
        if (
            tag not in TAGS
            or set(node.attrib) - ATTRS
            or (tag not in ("title", "desc", "text") and (node.text or "").strip())
        ):
            raise ValueError("Unsupported SVG element, attribute or content.")
        for key, value in node.attrib.items():
            if key in ("fill", "stroke"):
                pattern = r"(?:none|#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?|black|white|currentColor)"
            elif key in ("points", "viewBox"):
                pattern = r"[-\d.,\s]+"
            elif key == "d":
                pattern = r"[MmZzLlHhVvCcSsQqTtAa0-9.,\s+\-]+"
            else:
                pattern = SCALAR
            if len(value) > 8192 or not re.fullmatch(pattern, value):
                raise ValueError(f"Unsupported SVG {key} value.")
    dimensions = {}
    for key in ("width", "height"):
        if key in root.attrib:
            value = float(root.attrib[key])
            if not 0 < value <= 8192:
                raise ValueError("Invalid SVG dimensions.")
            dimensions[key] = value
    if dimensions.get("width", 1) * dimensions.get("height", 1) > MAX_PIXELS:
        raise ValueError("SVG exceeds pixel budget.")
    return {"nodes": len(nodes), **dimensions, "policy": "static geometry only"}


def image_open(raw, ext):
    try:
        from PIL import Image
    except ImportError as exc:
        raise TaskError(
            "vision_dependency", "Install the vision extra for raster inspection.", Status.BLOCKED
        ) from exc
    stream = io.BytesIO(raw)
    allowed = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
    img = Image.open(stream, formats=[allowed[ext]])
    if img.width * img.height > MAX_PIXELS or max(img.size) > 8192 or getattr(img, "n_frames", 1) != 1:
        img.close()
        raise ValueError("Image exceeds the single-frame or dimension limits.")
    return img


def inspect_asset(name, raw):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Asset is empty or exceeds the 6 MiB limit.")
    ext = PurePath(name).suffix.lower()
    result = {
        "name": name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "format": ext.lstrip("."),
        "source": "host-approved byte snapshot",
    }
    if ext == ".svg":
        result.update(sanitize_svg(raw))
    elif ext in (".png", ".jpg", ".jpeg", ".webp"):
        with image_open(raw, ext) as img:
            result.update(width=img.width, height=img.height)
            img.load()
            img.thumbnail((160, 160))
            sample = img.convert("RGBA")
            counts = Counter(
                {
                    hex_color(p[:3]): n
                    for n, p in sample.getcolors(sample.width * sample.height)
                    if p[3] == 255
                }
            )
            result["palette_sample"] = [{"hex": c, "pixels": n} for c, n in counts.most_common(6)]
            corners = [sample.getpixel((x, y)) for x in (0, sample.width - 1) for y in (0, sample.height - 1)]
            if len(set(corners)) == 1:
                from PIL import Image, ImageChops

                matte = Image.new("RGB", sample.size, corners[0][:3])
                foreground = (
                    ImageChops.difference(sample.convert("RGB"), matte)
                    .convert("L")
                    .point(lambda n: 255 if n > 24 else 0)
                )
                box = foreground.getbbox()
                if box:
                    left, top, right, bottom = box
                    result["foreground_estimate"] = {
                        "bounds_fraction": [
                            round(left / sample.width, 4),
                            round(top / sample.height, 4),
                            round(right / sample.width, 4),
                            round(bottom / sample.height, 4),
                        ],
                        "apparent_aspect": round((right - left) / (bottom - top), 4),
                        "method": "Thresholded foreground against matching corner colors; confirm object isolation.",
                    }
    elif ext in (".woff", ".woff2"):
        magic, flavor, length, tables, reserved = (
            struct.unpack_from(">4s4sIHH", raw) if len(raw) >= 48 else (None, None, 0, 0, 0)
        )
        if (
            magic != {".woff": b"wOFF", ".woff2": b"wOF2"}[ext]
            or length != len(raw)
            or reserved
            or not 1 <= tables <= 128
        ):
            raise ValueError("Invalid webfont container header.")
        result.update(
            tables=tables,
            inspection="Inventory header only. Font loading requires host validation and a license.",
        )
    elif ext == ".glb":
        if len(raw) < 24 or raw[:4] != b"glTF" or struct.unpack_from("<II", raw, 4) != (2, len(raw)):
            raise ValueError("Invalid glTF binary container.")
        length, kind = struct.unpack_from("<II", raw, 12)
        if kind != 0x4E4F534A or length > 262144 or length % 4 or 20 + length > len(raw):
            raise ValueError("Invalid or oversized glTF JSON chunk.")
        doc = strict_json(raw[20 : 20 + length].decode("utf8"))
        if type(doc) is not dict or doc.get("asset", {}).get("version") != "2.0":
            raise ValueError("Expected glTF version 2.0.")

        def passive(value):
            if isinstance(value, dict):
                if set(value) & {"uri", "extensions", "extensionsUsed", "extensionsRequired"}:
                    raise ValueError("Only self-contained glTF inventory without extensions is supported.")
                for nested in value.values():
                    passive(nested)
            elif isinstance(value, list):
                for nested in value:
                    passive(nested)

        passive(doc)
        pos = 20 + length
        if pos != len(raw) and (
            len(raw) - pos < 8 or struct.unpack_from("<II", raw, pos) != (len(raw) - pos - 8, 0x004E4942)
        ):
            raise ValueError("Invalid embedded binary chunk.")
        result.update(
            meshes=len(doc.get("meshes", [])),
            nodes=len(doc.get("nodes", [])),
            inspection="Container inventory; geometry was not rendered.",
        )
    elif ext == ".json":
        from .experience import validate_motion

        if len(raw) > 100_000:
            raise ValueError("Timeline document exceeds 100 KB.")
        validate_motion(strict_json(raw.decode("utf-8-sig")))
        result["format"] = "muse-motion"
    else:
        raise ValueError("Unsupported asset format.")
    return result


def issue(element, observed, evidence, severity, impact, fix, verify, category="measured"):
    return dict(
        element=element,
        issue=observed,
        evidence=evidence,
        severity=severity,
        impact=impact,
        improvement=fix,
        verification=verify,
        category=category,
    )


def alignment_findings(image):
    """Look for solid rectangular bands on a uniform canvas. Preserve source coordinates."""
    from PIL import Image

    w, h = image.size
    if min(w, h) < 12:
        return []
    thumb = image.convert("RGB")
    thumb.thumbnail((400, 400), Image.Resampling.NEAREST)
    sw, sh = thumb.size
    px = thumb.load()
    bg = px[0, 0]
    bands = []
    for y in range(sh):
        if px[0, y] != bg or px[sw - 1, y] != bg:
            continue
        x = next((i for i in range(1, sw - 1) if px[i, y] != bg), None)
        if x is None:
            continue
        color = px[x, y]
        right = x + 1
        while right < sw and px[right, y] == color:
            right += 1
        if right - x < max(8, sw // 10):
            continue
        if bands and bands[-1][1] == y and bands[-1][2:] == (x, right, color):
            bands[-1] = (bands[-1][0], y + 1, x, right, color)
        else:
            bands.append((y, y + 1, x, right, color))
    groups = {}
    for top, bottom, left, right, color in bands:
        if bottom - top < 3:
            continue
        key = (color, round((right - left) / max(3, sw * 0.04)), round((bottom - top) / max(2, sh * 0.03)))
        groups.setdefault(key, []).append((round(top * h / sh), round(bottom * h / sh), round(left * w / sw)))
    findings = []
    for group in groups.values():
        if len(group) < 3:
            continue
        xs = [box[2] for box in group]
        gaps = [b[0] - a[1] for a, b in zip(group, group[1:])]
        if max(xs) - min(xs) >= 4:
            findings.append(
                issue(
                    "Repeated horizontal bands",
                    "Leading edges differ.",
                    f"Approximate left edges in source px: {xs[:12]}",
                    "review",
                    "Related items may be harder to scan.",
                    "Align related elements to the same grid line.",
                    "Confirm these bands belong to the same component group.",
                    "measured geometry; grouping inferred",
                )
            )
        if max(gaps) - min(gaps) >= 4:
            findings.append(
                issue(
                    "Repeated horizontal bands",
                    "Vertical gaps differ.",
                    f"Approximate gaps in source px: {gaps[:12]}",
                    "review",
                    "Uneven spacing may imply an unintended grouping.",
                    "Apply one spacing token to equivalent gaps.",
                    "Confirm intended grouping in the layout source.",
                    "measured geometry; grouping inferred",
                )
            )
    return findings[:12]


def review_image(name, raw, samples):
    ext = PurePath(name).suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        return []
    with image_open(raw, ext) as img:
        observations = alignment_findings(img)
        rgba = img.convert("RGBA")
        if not samples:
            # Screen solid-color ink candidates. Pixel frequency alone cannot establish a text role.
            small = rgba.copy()
            small.thumbnail((320, 320))
            counts = Counter({p: n for n, p in small.getcolors(small.width * small.height) if p[3] == 255})
            common = counts.most_common(12)
            if common and common[0][1] > small.width * small.height * 0.45:
                bg = hex_color(common[0][0][:3])
                for color, count in common[1:]:
                    fg = hex_color(color[:3])
                    ratio = contrast(fg, bg)
                    if 8 <= count <= small.width * small.height * 0.1 and 1.1 < ratio < 4.5:
                        observations.append(
                            issue(
                                "Candidate foreground",
                                "A recurring color has low contrast against the dominant canvas.",
                                f"{fg} / {bg}: {ratio:.3f}:1 in the thumbnail palette.",
                                "review",
                                "Small text in this color could be hard to read.",
                                "Inspect the corresponding layer and darken text if confirmed.",
                                "Sample the actual adjacent surface and text size.",
                                "measured color pair; text role and adjacency unverified",
                            )
                        )
                        break
        for item in samples:
            points = [item["foreground"], item["background"]]
            if any(x >= img.width or y >= img.height for x, y in points):
                raise ValueError("Sample coordinates exceed the authorized image.")
            pair = [rgba.getpixel(tuple(p)) for p in points]
            if any(p[3] != 255 for p in pair):
                raise ValueError("Use opaque source pixels for contrast sampling.")
            fg, bg = [hex_color(p[:3]) for p in pair]
            ratio = contrast(fg, bg)
            threshold = 3 if item.get("large_text", False) else 4.5
            if ratio < threshold:
                observations.append(
                    issue(
                        item["label"],
                        "Sampled text colors have insufficient contrast.",
                        f"{fg} on {bg}, ratio {ratio:.4f}, threshold {threshold}.",
                        "high",
                        "Text may be difficult to read.",
                        "Increase separation between the foreground and surface.",
                        "Resample solid glyph interiors; verify size and adjacent background.",
                        "measured pair; text role supplied",
                    )
                )
        return observations


def optimize(name, raw):
    from PIL import Image

    with image_open(raw, PurePath(name).suffix.lower()) as img:
        img.thumbnail((768, 768), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.convert("RGBA").save(out, format="PNG")
        return out.getvalue()
