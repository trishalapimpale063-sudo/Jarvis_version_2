"""The JARVIS plugin (integrations/jarvis/quantum_analysis.py): request building, rendering and a live round trip.

The plugin is plain Python with no JARVIS imports at module level, so it is loaded here directly. When JARVIS is
installed beside QUANTUM, the installed copy must be identical to this reference copy.
"""

import importlib.util
import tempfile
import unittest
from pathlib import Path

from ..helpers import EXAMPLES, ROOT

PLUGIN = ROOT / "integrations" / "jarvis" / "quantum_analysis.py"
# The JARVIS desktop plugin runs QUANTUM from its own Windows virtual environment, which its installer creates.
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
INSTALLED = ROOT.parents[1] / "Jarvis_Upgraded" / "plugins" / "quantum_analysis.py"   # <ecosystem>\Agents\QUANTUM -> <ecosystem>


def load():
    spec = importlib.util.spec_from_file_location("quantum_jarvis_plugin", PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class UI:
    def __init__(self):
        self.panels = []

    def write_log(self, text):
        pass

    def show_content(self, title, text):
        self.panels.append((title, text))


class JarvisPluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.reports = Path(tempfile.mkdtemp(prefix="quantum-plugin-"))
        cls.mod._settings = lambda: {"quantum_dir": str(ROOT), "allow_training": True, "report_dir": str(cls.reports), "max_seconds": "110"}

    def test_contract_shape(self):
        p = self.mod.PLUGIN
        self.assertRegex(p["name"], r"^[a-zA-Z_][a-zA-Z0-9_]{0,63}$")
        self.assertEqual(p["parameters"]["type"], "OBJECT")
        self.assertEqual(p["parameters"]["required"], ["question"])
        self.assertTrue(all(f["type"] in {"text", "toggle", "choice", "password"} for f in self.mod.PLUGIN_SETTINGS["fields"]))

    def test_installed_copy_matches_reference(self):
        if not INSTALLED.is_file():
            self.skipTest("JARVIS plugin not installed beside QUANTUM")
        self.assertEqual(INSTALLED.read_bytes(), PLUGIN.read_bytes(), "the JARVIS copy drifted from integrations/jarvis/quantum_analysis.py")

    def test_request_is_protocol_v1(self):
        from quantum.schemas import TaskRequest

        req = self.mod.build_request("Summarise", "x.csv", "y", "train", 100)
        req["allowed_tools"] = self.mod._allowed_tools(ROOT)
        parsed = TaskRequest.parse(req)
        self.assertEqual((parsed.agent_id, parsed.context["dataset"], parsed.context["mode"], parsed.max_model_calls), ("quantum", "x.csv", "train", 0))
        self.assertNotIn("mode", self.mod.build_request("q", None, "", "delete_everything", 100)["context"])

    def needs_installed_quantum(self):
        if not VENV_PYTHON.is_file():
            self.skipTest("needs QUANTUM's virtual environment (.venv\\Scripts\\python.exe), which the installer "
                          "creates; a fresh checkout or CI has none")

    def test_live_round_trip_and_rendering(self):
        self.needs_installed_quantum()
        ui = UI()
        out = self.mod.run({"question": "What is the median revenue?", "file_path": str(EXAMPLES / "sales_synthetic.csv")}, player=ui)
        self.assertIn("median 965.685", out)
        self.assertTrue(ui.panels and ui.panels[0][1].startswith("Status: completed"))
        self.assertTrue(list(self.reports.glob("*.md")))

    def test_a_missing_data_file_is_spoken(self):
        self.needs_installed_quantum()
        self.assertIn("could not find", self.mod.run({"question": "x", "file_path": r"C:\nope\none.csv"}))

    def test_a_missing_installation_is_spoken(self):
        mod = load()
        mod._settings = lambda: {"quantum_dir": str(self.reports / "nowhere"), "allow_training": True,
                                 "report_dir": str(self.reports), "max_seconds": "110"}
        self.assertIn("QUANTUM is not installed at", mod.run({"question": "x"}))

    def test_spoken_errors(self):
        self.assertIn("what would you like", self.mod.run({"question": " "}).lower())
        blocked = {"status": "blocked", "summary": "Blocked: x", "errors": [{"code": "permission_denied", "message": "model_trainer: The host permission model_training required by model_trainer is missing."}],
                   "findings": [], "calculations": [], "suggested_next_steps": []}
        self.assertIn("Allow model training", self.mod._render("q", blocked, self.reports, None))


if __name__ == "__main__":
    unittest.main()
