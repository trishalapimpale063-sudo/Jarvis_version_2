import unittest

from jsonschema import Draft202012Validator

from muse import execute_task
from muse.__main__ import manifest
from muse.assets import sanitize_svg
from muse.evaluation import host, request
from muse.experience import motion
from muse.registry import REGISTRY
from muse.system import tokens
from muse.workflow import create


class ToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_pure_tools_through_agent(self):
        design = create("website", "Snack storefront", "Build a snack storefront", {}, [], [], set())
        scene = create("3d", "A box", "Propose a box", {}, [], [], set())["scene"]
        steps = {
            "design_brief": {
                "query": "A site aimed at teachers. Must support search.",
                "objective": "Help teachers find lessons",
            },
            "color_converter": {"rgb": [255, 0, 0]},
            "palette_generator": {"primary": "#345", "scheme": "complementary"},
            "contrast_calculator": {"foreground": "#000", "background": "#fff"},
            "typography_scale": {},
            "spacing_scale": {},
            "design_tokens": {"theme": "dark"},
            "token_validator": {"tokens": tokens()},
            "layout_validator": {"layout": design["layout"]},
            "accessibility_checker": {"elements": []},
            "timeline_builder": {},
            "timeline_validator": {"timeline": motion()},
            "scene_validator": {"scene": scene},
            "hub_validator": {"document": {"kind": "map", "title": "Test", "labels": ["A"]}},
            "creative_reference": {"query": "keyboard accessibility"},
            "design_revision": {
                "approved": design,
                "path": ["tokens", "border", "radius"],
                "value": 9,
                "feedback": "Round the edges.",
            },
        }
        for name, args in steps.items():
            with self.subTest(name=name):
                out = await execute_task(request({"steps": [{"tool": name, "inputs": args}]}), host())
                self.assertEqual(out.status, "completed", out.errors)
                body = out.calculations[0]["inputs"]
                if name == "design_brief":
                    self.assertEqual(body["audience"], "teachers")
                    self.assertIn("Must support search", body["requirements"])
                if name == "contrast_calculator":
                    self.assertEqual(body["ratio"], 21)
                if name == "color_converter":
                    self.assertEqual(body["hsl"], [0, 100, 50])

    def test_manifest_and_schemas(self):
        self.assertEqual(sorted(REGISTRY), manifest()["available_tools"])
        for t in REGISTRY.values():
            for schema in (t.inputs, t.outputs):
                Draft202012Validator.check_schema(schema)

    def test_color_boundaries_and_scales(self):
        from muse.system import contrast, convert, validate_tokens

        self.assertEqual(convert({"hsl": [120, 100, 50]})["hex"], "#00FF00")
        self.assertAlmostEqual(contrast("#777", "#fff"), 4.47808945, places=6)
        for theme in ("light", "dark", "high-contrast"):
            self.assertTrue(validate_tokens(tokens("#FFFF00", theme))["valid"])
        bad = tokens()
        bad["color"]["text"] = bad["color"]["surface"]
        with self.assertRaises(ValueError):
            validate_tokens(bad)

    def test_unsafe_svg_and_safe_export(self):
        from muse.exports import flow_svg

        self.assertGreater(sanitize_svg(flow_svg(["<Action>", "Done"]).encode())["nodes"], 2)
        for doc in (
            b"<!DOCTYPE svg><svg/>",
            b'<svg><image href="https://invalid"/></svg>',
            b'<svg onload="ignored"/>',
            b'<svg><rect fill="url(anything)"/></svg>',
        ):
            with self.assertRaises(ValueError):
                sanitize_svg(doc)

    def test_layouts_are_domain_specific(self):
        def package(q):
            return create("website", q, q, {}, [], [], set())

        gallery, store = package("Photographer portfolio"), package("Shopping for snacks")
        self.assertNotEqual(gallery["layout"]["journey"], store["layout"]["journey"])
        self.assertNotEqual(gallery["tokens"]["color"]["primary"], store["tokens"]["color"]["primary"])

    def test_no_script_interpretation(self):
        from muse.exports import preview

        title = "<script>unsupported()</script>"
        d = create("website", title, title, {"brief": {"brand": title}}, [], [], set())
        html = preview(d)
        self.assertNotIn(title, html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("default-src 'none'", html)

    def test_invalid_scene_timeline_and_hub(self):
        from muse.experience import scene, validate_motion, validate_scene

        m = motion()
        m["keyframes"].reverse()
        with self.assertRaises(ValueError):
            validate_motion(m)
        s = scene("Proxy", [], {})
        s["objects"][0]["parent"] = "missing"
        with self.assertRaises(ValueError):
            validate_scene(s)
