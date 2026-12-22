"""Only presentation preferences. Never read or rewrite the API-key document."""
from dataclasses import asdict, dataclass
import json
import re
from pathlib import Path
import os
import tempfile


PATH = Path(__file__).resolve().parents[1] / "config" / "ultimate.json"
PRESETS = ("Classic JARVIS", "Minimal AI", "Neural Intelligence", "Voice dots", "Original HUD",
           "Claude style · Light", "Claude style · Dark", "Voice orb")
CLAUDE_PRESETS = tuple(name for name in PRESETS if name.startswith("Claude style"))
PALETTES = {"Ion Blue": "#57d8ec", "Deep Violet": "#a6adff", "Aurora": "#8de7c2"}
STYLES = {"Current style": "", "Concise": "Lead with the answer and keep the wording short.",
          "Conversational": "Use natural, conversational language and short paragraphs.",
          "Study coach": "Explain one idea at a time with a small example. If the user is stuck, offer one concrete next step. When they ask for the answer, give it first.",
          "Project partner": "Lead with the outcome, flag what is still unverified, and suggest the most useful next action. Keep updates short during tasks.",
          "Step by step": "Break multi-part explanations into clearly ordered steps."}
POWER = {"Normal": 33, "Low power": 100, "Still": 0}
CORNERS = ("Bottom right", "Bottom left", "Top right", "Top left")
SHORTCUTS = ("Ctrl+Shift+F9", "Ctrl+Shift+F10", "Ctrl+Shift+F12", "Ctrl+Alt+F9")
ASSIST_SHORTCUTS = ("Ctrl+Shift+F8", "Ctrl+Alt+F8", "Ctrl+Shift+F7", "Off")
ASSIST_SPEEDS = {"Normal": 900, "Careful": 2000, "Fast": 400}


# Never approvable for Desktop Copilot, whatever a settings file says: sign-in, consent and password-manager windows.
NEVER_COPILOT = frozenset({
    # sign-in, consent and password-manager windows
    "lockapp.exe", "logonui.exe", "consent.exe", "credentialuibroker.exe", "winlogon.exe",
    "keepass.exe", "keepassxc.exe", "1password.exe", "bitwarden.exe", "dashlane.exe", "lastpass.exe", "enpass.exe",
    "authy desktop.exe", "proton pass.exe", "pwsafe.exe", "keeweb.exe", "nordpass.exe", "roboform.exe",
    "keeperpasswordmanager.exe", "keeper password manager.exe", "stpass.exe", "winauth.exe",
    # hosts that run many different apps: approving one would approve all of them
    "applicationframehost.exe", "explorer.exe", "python.exe", "pythonw.exe", "java.exe", "javaw.exe",
    "rundll32.exe", "dllhost.exe", "mmc.exe", "svchost.exe", "msedgewebview2.exe"})
_PROCESS = re.compile(r"[\w .()+-]{1,72}\.exe")


def city(value) -> str:
    return " ".join(value.split())[:60] if isinstance(value, str) else ""


def approved_apps(value) -> tuple:
    """A clean tuple of process names: lower case, .exe, never a blocked one, no duplicates, at most 40."""
    out = []
    for item in value if isinstance(value, (list, tuple)) else ():
        name = item.strip().casefold() if isinstance(item, str) else ""
        if _PROCESS.fullmatch(name) and name not in NEVER_COPILOT and name not in out:
            out.append(name)
    return tuple(out[:40])


@dataclass(frozen=True, slots=True)
class Preferences:
    preset: str = "Voice orb"
    palette: str = next(iter(PALETTES))
    power: str = "Normal"
    style: str = next(iter(STYLES))
    background: bool = True
    floating: bool = False
    corner: str = CORNERS[0]
    topmost: bool = True
    push_to_talk: bool = False
    shortcut: str = SHORTCUTS[0]
    assist_shortcut: str = ASSIST_SHORTCUTS[0]
    assist_speed: str = "Normal"
    assist_instructions: str = ""
    assist_read_aloud: bool = False
    briefing: bool = False             # no longer used (Your World used to need it); kept so saved files still load
    tour_seen: bool = False
    world_dashboard: bool = True       # Your World shows the local dashboard (owner's choice, 9 Dec 2026)
    weather_city: str = ""             # optional: Your World offers a weather check for this city (cloud mode only)
    copilot_apps: tuple = ()           # apps the owner approved for Desktop Copilot, as process names such as "chrome.exe"

    @classmethod
    def load(cls, path=None):
        path = path or PATH
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(values, dict):
            return cls()
        choices = {"preset": PRESETS, "palette": PALETTES, "power": POWER,
                   "corner": CORNERS, "shortcut": SHORTCUTS, "style": STYLES,
                   "assist_shortcut": ASSIST_SHORTCUTS, "assist_speed": ASSIST_SPEEDS}
        valid = {}
        for key, default in asdict(cls()).items():
            value = values.get(key, default)
            if isinstance(default, bool):
                valid[key] = value if type(value) is bool else default
            elif key == "weather_city":
                valid[key] = city(value)
            elif key == "copilot_apps":
                valid[key] = approved_apps(value)
            elif key == "assist_instructions":
                valid[key] = value.strip()[:300] if isinstance(value, str) else ""
            elif isinstance(value, str) and value in choices[key]:
                valid[key] = value
        return cls(**valid)

    def save(self, path=None):
        path = path or PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
            tmp = Path(f.name)
            json.dump(asdict(self), f, indent=2)
        try:
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
