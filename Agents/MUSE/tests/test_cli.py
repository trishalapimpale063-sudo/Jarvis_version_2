import json
import tempfile
import unittest
from pathlib import Path

from muse.__main__ import arguments, run
from muse.evaluation import fixture_png

from importlib.util import find_spec

HAS_PILLOW = find_spec("PIL") is not None
NEEDS_PILLOW = "Pillow is not installed; install the test extra: pip install -e .[test]"

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.IsolatedAsyncioTestCase):
    async def call(self, *args):
        return await run(arguments().parse_args(list(args)))

    async def test_public_commands(self):
        for flag, key in (
            ("--manifest", "entry_point"),
            ("--health", "deterministic"),
            ("--diagnostics", "model_provider"),
        ):
            self.assertIn(key, await self.call(flag))
        self.assertTrue(await self.call("--list-tools"))
        for flags in (
            ("--input", "examples/dashboard.json"),
            ("--input", "examples/hub-map.json"),
            ("--input", "examples/museum-brief.json", "--mode", "website"),
            ("--query", "Develop a visual identity for an AI product", "--mode", "branding"),
            ("--query", "Design a reactive AI core animation", "--mode", "motion"),
            ("--mock", "--query", "Test creative design workflow"),
        ):
            out = await self.call("--workspace", str(ROOT), *flags)
            self.assertEqual(out["status"], "completed", out["errors"])
        self.assertIn(
            "color",
            await self.call(
                "--workspace",
                str(ROOT),
                "--tokens",
                "--mode",
                "design-system",
                "--input",
                "examples/museum-brief.json",
            ),
        )

    @unittest.skipUnless(HAS_PILLOW, NEEDS_PILLOW)                  # draws its input images with Pillow
    async def test_reference_cli_and_approved_package(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".work" / "tmp") as temp:
            root = Path(temp)
            (root / "front.png").write_bytes(fixture_png("front"))
            (root / "scene.json").write_text(
                json.dumps({"scene": {"faces": {"front.png": "front"}}, "references": ["front.png"]})
            )

            async def call(*args):
                return await self.call("--workspace", temp, *args)

            crit = await call("--mode", "critique", "--input", "front.png")
            self.assertEqual(crit["status"], "completed")
            scene = await call("--mode", "3d", "--input", "scene.json", "--reference", "front.png")
            self.assertEqual(scene["status"], "completed")
            meta = await call("--inspect", "--input", "front.png")
            self.assertEqual(meta["calculations"][0]["inputs"]["assets"][0]["width"], 200)
            (root / "approved.json").write_text(json.dumps(scene["calculations"][0]["inputs"]))
            preview = await call("--mode", "prototype", "--input", "approved.json", "--export", "html")
            artifact = preview["calculations"][0]["inputs"]["artifact"]
            self.assertTrue((root / ".muse" / artifact["ref"]).is_file())

    async def test_json_cannot_grant_exports(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".work" / "tmp") as temp:
            file = Path(temp) / "brief.json"
            file.write_text(json.dumps({"mode": "prototype", "export": "html"}))
            out = await self.call("--workspace", temp, "--input", file.name)
            self.assertEqual(out["status"], "blocked")
            self.assertFalse((file.parent / ".muse").exists())
