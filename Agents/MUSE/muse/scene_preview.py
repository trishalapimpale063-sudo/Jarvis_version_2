"""Prepare a bounded procedural mesh and an offline HTML viewer for a validated MUSE scene."""

import base64
import hashlib
import html
import json
import math
from importlib.resources import files

from .experience import validate_scene
from .system import hex_color, rgb

SEGMENTS = 24
MAX_TRIANGLES = 2048


def primitives(kind, dimensions):
    """Yield outward-wound triangles about the local origin. Y points up and +Z faces the viewer."""
    x, y, z = (dimensions[k] / 2 for k in ("width", "height", "depth"))
    if kind == "cylinder":
        ring = [
            (x * math.cos(i * math.tau / SEGMENTS), z * math.sin(i * math.tau / SEGMENTS))
            for i in range(SEGMENTS)
        ]
        for i, (ax, az) in enumerate(ring):
            bx, bz = ring[(i + 1) % SEGMENTS]
            a, b, c, d = (ax, -y, az), (ax, y, az), (bx, y, bz), (bx, -y, bz)
            yield a, b, c
            yield a, c, d
            yield (0, y, 0), c, b
            yield (0, -y, 0), a, d
        return
    if kind == "plane":
        a, b, c, d = (-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)
        yield a, b, c
        yield a, c, d
        return
    verts = [
        (-x, -y, -z),
        (x, -y, -z),
        (x, y, -z),
        (-x, y, -z),
        (-x, -y, z),
        (x, -y, z),
        (x, y, z),
        (-x, y, z),
    ]
    for a, b, c, d in ((4, 5, 6, 7), (1, 0, 3, 2), (0, 4, 7, 3), (5, 1, 2, 6), (7, 6, 2, 3), (0, 1, 5, 4)):
        yield verts[a], verts[b], verts[c]
        yield verts[a], verts[c], verts[d]


def local_transform(point, rotation, position):
    x, y, z = point
    (sx, cx), (sy, cy), (sz, cz) = rotation
    y, z = y * cx - z * sx, y * sx + z * cx
    x, z = x * cy + z * sy, -x * sy + z * cy
    return (x * cz - y * sz + position[0], x * sz + y * cz + position[1], z + position[2])


def mesh(scene):
    """Apply child-to-parent transforms in mm, then fit the whole assembly to a unit sphere."""
    validate_scene(scene)
    counts = {"box": 12, "reference proxy": 12, "plane": 2, "cylinder": 4 * SEGMENTS}
    if any(o["dimensions_mm"] is None for o in scene["objects"]):
        return [], "Supply dimensions for each part to render the assembly."
    if sum(counts[o["geometry"]] for o in scene["objects"]) > min(
        MAX_TRIANGLES, scene["budget"]["max_triangles"]
    ):
        return [], "The assembly exceeds the preview triangle budget."
    chains = {}
    triangles = []
    for part in scene["objects"]:
        rotation = [(math.sin(math.radians(v)), math.cos(math.radians(v))) for v in part["rotation_degrees"]]
        chain = [(rotation, part["position"]), *chains.get(part["parent"], ())]
        chains[part["id"]] = chain
        for tri in primitives(part["geometry"], part["dimensions_mm"]):
            world = []
            for vertex in tri:
                for rot, pos in chain:
                    vertex = local_transform(vertex, rot, pos)
                world.append(vertex)
            triangles.append(world)
    points = [p for tri in triangles for p in tri]
    center = [(min(p[j] for p in points) + max(p[j] for p in points)) / 2 for j in range(3)]
    radius = max(math.dist(p, center) for p in points)
    if not radius:
        return [], "The supplied dimensions cannot be resolved at this scale."
    return [
        [[round((p[i] - center[i]) / radius, 7) for i in range(3)] for p in tri] for tri in triangles
    ], None


def elevation(triangles, color):
    """Orthographic front view. Faces perpendicular to the front plane have zero area."""
    faces = []
    for a, b, c in sorted(triangles, key=lambda tri: sum(p[2] for p in tri)):
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-9:
            continue
        coords = " ".join(f"{120 + p[0] * 105:.2f},{120 - p[1] * 105:.2f}" for p in (a, b, c))
        faces.append(f'<polygon fill="{color}" points="{coords}"/>')
    return (
        '<svg viewBox="0 0 240 240" role="img" aria-label="Front elevation of the supplied geometry">'
        + "".join(faces)
        + "</svg>"
    )


def scene_html(design, interactive):
    scene = design["scene"]
    triangles, reason = mesh(scene)
    colors = design["tokens"]["color"]
    accent = hex_color(rgb(colors["primary"]))
    title = html.escape(design["brief"].get("brand") or scene["title"])
    rows = []
    for o in scene["objects"]:
        sizes = o["dimensions_mm"]
        size = (
            " × ".join(f"{sizes[k]:g}" for k in ("width", "height", "depth"))
            if sizes
            else "Awaiting dimensions"
        )
        rows.append(
            f'<tr><th scope="row">{html.escape(o["id"])}</th><td>{html.escape(o["geometry"])}</td><td>{size}</td></tr>'
        )
    overview = elevation(triangles, accent) if triangles else ""
    mode = reason or "Front elevation"
    statement = "The preview uses the supplied dimensions and a single matte color."
    if any(o["geometry"] == "reference proxy" for o in scene["objects"]):
        statement += " Reference proxies appear as bounding boxes."
    if any(o["textures"] for o in scene["objects"]):
        statement += (
            " Original artwork is recorded in the scene specification and is omitted from this geometry view."
        )
    ui = script = ""
    script_policy = "'none'"
    if interactive and triangles:
        js = files("muse").joinpath("orbit.js").read_text(encoding="utf8")
        digest = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode("ascii")
        script_policy = f"'sha256-{digest}'"
        data = {
            "triangles": triangles,
            "color": [round(c / 255, 5) for c in rgb(accent)],
            "fov": scene["camera"]["vertical_fov"],
            "lights": [[l["position_relative"], l["intensity_ratio"]] for l in scene["lighting_setup"]],
        }
        encoded = html.escape(json.dumps(data, separators=(",", ":"), allow_nan=False), quote=True)
        ui = f'''<canvas hidden id="viewport" tabindex="0" aria-label="Orbit the 3D model" aria-describedby="instructions" data-model="{encoded}"></canvas>'''
        script = f"""<div hidden id="controls"><button id="left" type="button">Rotate left</button><button id="right" type="button">Rotate right</button><button id="front" type="button">Front</button><button id="rear" type="button">Rear</button><button id="reset" type="button">Reset view</button>
<p id="instructions">Drag to orbit. Use the arrow keys to turn or tilt, and Home to reset.</p></div><script>{js}</script>"""
    css = """
*{box-sizing:border-box}body{margin:0;background:#f7f6f1;color:#1c2924;font:1rem/1.5 system-ui,sans-serif}
main{max-width:68rem;margin:auto;padding:clamp(1rem,4vw,3rem)}h1{font:clamp(2.5rem,6vw,5rem)/1.06 Georgia,serif;letter-spacing:-.04em;margin:.1em 0 .5em;overflow-wrap:anywhere}
h2{font-size:1.25rem;margin:0 0 .6rem}p{max-width:65ch}figure{margin:0}figcaption{margin:.55rem 0 1rem;font-size:.9rem}
.stage{background:#e4e9e2;border:1px solid #b6c2b9;border-radius:.6rem;display:grid;place-items:center;height:clamp(17rem,47vw,32rem);overflow:hidden}
canvas,.stage svg{width:100%;height:100%;display:block}.stage:empty{display:none}canvas{touch-action:none;cursor:grab}canvas:active{cursor:grabbing}
[hidden]{display:none!important}button{font:inherit;font-weight:550;color:inherit;background:#fff;border:1px solid #9aaba0;border-radius:.4rem;padding:.55rem .9rem;margin:.2rem .15rem .2rem 0;cursor:pointer}
:focus-visible{outline:3px solid #1b5943;outline-offset:2px}canvas:focus-visible{outline-offset:-5px}table{border-collapse:collapse;text-align:left;width:100%;font-size:.92rem}
th,td{padding:.55rem .25rem;border-bottom:1px solid #bdc7bf;overflow-wrap:anywhere}thead th{font-size:.8rem}#instructions{font-size:.88rem}
@media(min-width:55rem){.work{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(18rem,1fr);gap:2rem}}
"""
    # The fixed script reads numeric mesh data. Client strings appear only in escaped text.
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src {script_policy}; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{title}</title><style>{css}</style></head><body><main><header><h1>{title}</h1></header><div class="work"><figure>
<div class="stage">{overview}{ui}</div><figcaption id="status" role="status">{mode}</figcaption>{script}</figure><section><h2>Parts and dimensions</h2>
<table><thead><tr><th>Part</th><th>Shape</th><th>W × H × D (mm)</th></tr></thead><tbody>{"".join(rows)}</tbody></table><p>{statement}</p>
</section></div></main></body></html>"""
