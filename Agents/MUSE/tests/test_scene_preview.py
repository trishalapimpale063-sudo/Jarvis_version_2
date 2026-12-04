import base64
import hashlib
import json
import math
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from muse.__main__ import arguments, run
from muse.experience import scene
from muse.exports import export
from muse.scene_preview import mesh, primitives
from muse.workflow import create

ROOT = Path(__file__).resolve().parents[1]
DIMS = {"width": 20, "height": 10, "depth": 6}


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class ScenePreviewTests(unittest.IsolatedAsyncioTestCase):
    def design(self, settings):
        return create("3d", "Propose a form", "Propose a form", {"scene": settings}, [], [], set())

    def test_normals_scale_and_geometry_types(self):
        for kind, count in (("box", 12), ("reference proxy", 12), ("plane", 2), ("cylinder", 96)):
            with self.subTest(kind=kind):
                raw = list(primitives(kind, DIMS))
                self.assertEqual(len(raw), count)
                for a, b, c in raw:
                    u = [b[i] - a[i] for i in range(3)]
                    v = [c[i] - a[i] for i in range(3)]
                    normal = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
                    if kind == "plane":
                        self.assertGreater(normal[2], 0)
                    else:
                        self.assertGreater(sum(normal[i] * a[i] for i in range(3)), 0)
                output, reason = mesh(scene("Study", [], {"geometry": kind, "dimensions_mm": DIMS}))
                self.assertIsNone(reason)
                self.assertAlmostEqual(max(math.hypot(*p) for tri in output for p in tri), 1, places=6)

    def test_nested_transform_equivalent_to_world_transform(self):
        parent = {
            "id": "mount",
            "geometry": "box",
            "dimensions_mm": DIMS,
            "position": [0, 30, 0],
            "rotation_degrees": [0, 90, 0],
        }
        child = {
            "id": "tip",
            "parent": "mount",
            "geometry": "box",
            "dimensions_mm": DIMS,
            "position": [0, 0, 12],
        }
        local = scene("Study", [], {"dimensions_mm": DIMS, "parts": [parent, child]})
        world_child = {**child, "parent": "product", "position": [12, 30, 0], "rotation_degrees": [0, 90, 0]}
        flat = scene("Study", [], {"dimensions_mm": DIMS, "parts": [parent, world_child]})
        self.assertEqual(mesh(local), mesh(flat))

    def test_quantity_budget_and_missing_measurements(self):
        d = self.design({})
        text = export(d, "scene-html")
        self.assertIn("Awaiting dimensions", text)
        self.assertNotIn("<canvas", text)
        d = self.design({"geometry": "box", "dimensions_mm": DIMS})
        d["scene"]["budget"]["max_triangles"] = 11
        self.assertIn("exceeds the preview triangle budget", export(d, "scene-html"))
        self.assertNotIn("<script>", export(d, "scene-html"))

    def test_csp_trust_boundary_and_static_export(self):
        d = self.design({"geometry": "box", "dimensions_mm": DIMS})
        d["brief"]["brand"] = "<em>Example & Co</em>"
        static = export(d, "html")
        self.assertIn("<svg", static)
        self.assertNotIn("<script>", static)
        doc = export(d, "scene-html")
        self.assertIn("&lt;em&gt;Example &amp; Co&lt;/em&gt;", doc)
        parser = Tags()
        parser.feed(doc)
        self.assertNotIn("em", [t for t, _ in parser.tags])
        self.assertEqual([t for t, _ in parser.tags].count("script"), 1)
        js = doc.split("<script>")[1].split("</script>")[0]
        digest = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
        csp = next(a["content"] for t, a in parser.tags if t == "meta" and "http-equiv" in a)
        self.assertIn(f"script-src 'sha256-{digest}'", csp)
        self.assertIn("default-src 'none'", csp)
        self.assertNotIn("unsafe-eval", csp)
        model = json.loads(next(a["data-model"] for t, a in parser.tags if t == "canvas"))
        self.assertEqual(len(model["triangles"]), 12)
        self.assertNotIn("Example", str(model))

    async def test_cli_export_requires_host_grant_and_creates_html(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".work" / "tmp") as temp:
            path = Path(temp) / "input.json"
            fixture = json.loads((ROOT / "examples" / "dispenser-scene.json").read_text())
            path.write_text(json.dumps({**fixture, "export": "scene-html"}), encoding="utf8")
            flags = ["--workspace", temp, "--input", path.name]
            denied = await run(arguments().parse_args(flags))
            self.assertEqual(denied["status"], "blocked")
            good = await run(arguments().parse_args(flags + ["--export", "scene-html"]))
            self.assertEqual(good["status"], "completed", good["errors"])
            ref = good["calculations"][0]["inputs"]["artifact"]
            self.assertEqual(ref["format"], "html")
            raw = (path.parent / ".muse" / ref["ref"]).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(), ref["sha256"])
            self.assertEqual(raw, (ROOT / "examples" / "dispenser-preview.html").read_bytes())
