"""
core/app_index.py — know what is INSTALLED, then open the right thing.

Why: "open YouTube" used to fall through to pressing Win, typing the name and hitting Enter after a
fixed 0.9 s. If Windows had not finished its search yet, Enter ran the default "search the web" entry
— Bing in Edge — even though YouTube was installed. Now apps are looked up in a real index built from

    * Start Menu + Desktop shortcuts (this is where Chrome/Edge "installed web apps" such as YouTube live)
    * Microsoft Store / UWP apps (PowerShell Get-StartApps)
    * the App Paths + Uninstall registry keys
    * a few well-known per-user installs (Spotify, Discord, Telegram …)

and matched with a forgiving fuzzy scorer. Nothing is ever typed into the Start menu.
Windows scanners are guarded; the scoring/ranking helpers are pure Python and OS-independent.
"""
from __future__ import annotations

import difflib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import threading
import time
import webbrowser
from dataclasses import dataclass
from pathlib import Path

_WIN = platform.system() == "Windows"
_NOWIN: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} if _WIN else {}


@dataclass
class AppEntry:
    name: str                 # display name, e.g. "YouTube"
    target: str               # .lnk / .exe path, AppUserModelID, or URI
    kind: str                 # lnk | uwp | exe | uri
    source: str = ""          # startmenu | desktop | getstartapps | apppaths | uninstall | known
    args: str = ""
    exe: str = ""             # executable file name (lower-case) — used to find the window afterwards
    pwa: bool = False         # Chrome/Edge installed web app: its window belongs to the browser process

    def process_stem(self) -> str:
        return Path(self.exe).stem.lower() if self.exe else ""


# ═════════════════════════════════════════════════════════════════════════════
#  Matching (pure Python)
# ═════════════════════════════════════════════════════════════════════════════
_SYN = {
    "yt": "youtube", "you tube": "youtube", "youtubemusic": "youtube music", "yt music": "youtube music",
    "vscode": "visual studio code", "vs code": "visual studio code", "code": "visual studio code",
    "chrome": "google chrome", "edge": "microsoft edge", "gmail": "gmail", "insta": "instagram", "fb": "facebook",
    "whats app": "whatsapp", "files": "file explorer", "explorer": "file explorer", "my computer": "file explorer",
    "cmd": "command prompt", "calc": "calculator", "ppt": "powerpoint", "power point": "powerpoint",
    "ms word": "word", "ms excel": "excel", "teams": "microsoft teams", "ms teams": "microsoft teams",
    "notepad plus plus": "notepad++", "obs": "obs studio", "epic": "epic games launcher", "settings": "settings",
}
_BAD_NAME = re.compile(r"uninstall|setup|installer|updater|readme|\bhelp\b|manual|licen[sc]e|website|support|"
                       r"documentation|release notes|repair|crash|diagnos|redistributable|vcredist", re.I)
_SRC_RANK = {"startmenu": 3, "desktop": 3, "getstartapps": 3, "known": 3, "apppaths": 2, "uninstall": 1}


def norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", (s or "").lower())


def _tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[\W_]+", (s or "").lower()) if t]


def variants(query: str) -> list[str]:
    q = re.sub(r"\s+", " ", (query or "").strip().lower())
    q = re.sub(r"^(?:the|my)\s+", "", q)
    q = re.sub(r"\s+(?:app|application|program|software)$", "", q)
    out = [q]
    for key in (q, q.replace(" ", "")):
        if key in _SYN and _SYN[key] not in out:
            out.append(_SYN[key])
    return [v for v in out if v]


def score(query: str, name: str) -> float:
    nq, nn = norm(query), norm(name)
    if not nq or not nn:
        return 0.0
    if nq == nn:
        s = 100.0
    else:
        qt, nt = _tokens(query), _tokens(name)
        if nn.startswith(nq):
            s = 88.0
        elif qt and all(any(u == t or u.startswith(t) for u in nt) for t in qt):
            s = 80.0
        elif nq in nn:
            s = 72.0
        elif len(nn) >= 4 and nn in nq:
            s = 62.0
        else:
            r = difflib.SequenceMatcher(None, nq, nn).ratio()
            s = 50.0 + (r - 0.80) * 100.0 if r >= 0.80 else 0.0
        if s:
            s -= min(15.0, max(0, len(nn) - len(nq)) * 0.4)
    if s and _BAD_NAME.search(name):
        s -= 40.0
    return s


def rank(query: str, entries: list[AppEntry], limit: int = 5, min_score: float = 55.0) -> list[tuple[float, AppEntry]]:
    vs = variants(query)
    seen, scored = set(), []
    for e in entries:
        key = (norm(e.name), e.target.lower())
        if key in seen:
            continue
        seen.add(key)
        s = max((score(v, e.name) for v in vs), default=0.0)
        if s >= min_score:
            scored.append((s + _SRC_RANK.get(e.source, 0) * 0.1, e))
    scored.sort(key=lambda t: t[0], reverse=True)
    return scored[:limit]


def parse_startapps_json(text: str) -> list[AppEntry]:
    """Output of `Get-StartApps | ConvertTo-Json` → entries."""
    try:
        data = json.loads((text or "").strip() or "[]")
    except Exception:
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    for d in data if isinstance(data, list) else []:
        name, appid = str(d.get("Name") or "").strip(), str(d.get("AppID") or "").strip()
        if name and appid:
            out.append(AppEntry(name=name, target=appid, kind="uwp", source="getstartapps"))
    return out


# ═════════════════════════════════════════════════════════════════════════════
#  Windows scanners
# ═════════════════════════════════════════════════════════════════════════════
def _resolve_lnk(path: str) -> tuple[str, str]:
    try:
        from win32com.client import Dispatch      # type: ignore
        lk = Dispatch("WScript.Shell").CreateShortCut(path)
        return str(lk.TargetPath or ""), str(lk.Arguments or "")
    except Exception:
        return "", ""


def _scan_shortcuts() -> list[AppEntry]:
    env = os.environ
    home = env.get("USERPROFILE", str(Path.home()))
    roots = [
        (Path(env.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs", "startmenu"),
        (Path(env.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs", "startmenu"),
        (Path(home) / "Desktop", "desktop"), (Path(env.get("PUBLIC", r"C:\Users\Public")) / "Desktop", "desktop"),
        (Path(home) / "OneDrive/Desktop", "desktop"),
    ]
    try:
        import pythoncom                           # type: ignore
        pythoncom.CoInitialize()
    except Exception:
        pythoncom = None
    out: list[AppEntry] = []
    for root, src in roots:
        if not root.exists():
            continue
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                if not f.lower().endswith((".lnk", ".appref-ms")):
                    continue
                full = os.path.join(dirpath, f)
                tgt, args = _resolve_lnk(full) if f.lower().endswith(".lnk") else ("", "")
                exe = os.path.basename(tgt).lower() if tgt else ""
                pwa = ("--app-id=" in args or "--app=" in args or "chrome apps" in full.lower()
                       or "chrome_proxy" in exe or "msedge_proxy" in exe)
                out.append(AppEntry(name=Path(f).stem, target=full, kind="lnk", source=src, args=args, exe=exe, pwa=pwa))
    try:
        if pythoncom:
            pythoncom.CoUninitialize()
    except Exception:
        pass
    return out


def _scan_uwp() -> list[AppEntry]:
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, **_NOWIN)
        return parse_startapps_json(r.stdout)
    except Exception as e:
        print(f"[AppIndex] Get-StartApps failed: {e}")
        return []


def _scan_registry() -> list[AppEntry]:
    out: list[AppEntry] = []
    try:
        import winreg
    except Exception:
        return out

    def _enum(hive, path, view):
        try:
            with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as k:
                i = 0
                while True:
                    try:
                        yield winreg.EnumKey(k, i)
                    except OSError:
                        return
                    i += 1
        except OSError:
            return

    views = (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
    ap = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in views:
            for sub in _enum(hive, ap, view):
                try:
                    with winreg.OpenKey(hive, ap + "\\" + sub, 0, winreg.KEY_READ | view) as k:
                        path = str(winreg.QueryValueEx(k, "")[0]).strip().strip('"')
                    if path.lower().endswith(".exe") and os.path.exists(path):
                        out.append(AppEntry(name=Path(sub).stem, target=path, kind="exe", source="apppaths", exe=Path(path).name.lower()))
                except OSError:
                    continue
    un = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in views:
            for sub in _enum(hive, un, view):
                try:
                    with winreg.OpenKey(hive, un + "\\" + sub, 0, winreg.KEY_READ | view) as k:
                        def _v(n):
                            try:
                                return str(winreg.QueryValueEx(k, n)[0])
                            except OSError:
                                return ""
                        name, icon, loc = _v("DisplayName"), _v("DisplayIcon"), _v("InstallLocation")
                    icon = icon.split(",")[0].strip().strip('"')
                    if name and icon.lower().endswith(".exe") and os.path.exists(icon) and not _BAD_NAME.search(name):
                        out.append(AppEntry(name=name, target=icon, kind="exe", source="uninstall", exe=Path(icon).name.lower()))
                except OSError:
                    continue
    return out


def _scan_known() -> list[AppEntry]:
    env = os.environ
    cands = [
        ("Spotify", r"%APPDATA%\Spotify\Spotify.exe", ""),
        ("Discord", r"%LOCALAPPDATA%\Discord\Update.exe", "--processStart Discord.exe"),
        ("Telegram", r"%APPDATA%\Telegram Desktop\Telegram.exe", ""),
        ("Zoom", r"%APPDATA%\Zoom\bin\Zoom.exe", ""),
        ("VLC media player", r"%ProgramFiles%\VideoLAN\VLC\vlc.exe", ""),
    ]
    out = []
    for name, p, args in cands:
        full = os.path.expandvars(p)
        if os.path.exists(full):
            out.append(AppEntry(name=name, target=full, kind="exe", source="known", args=args, exe=Path(full).name.lower()))
    return out


# ═════════════════════════════════════════════════════════════════════════════
#  The index
# ═════════════════════════════════════════════════════════════════════════════
class AppIndex:
    TTL = 15 * 60

    def __init__(self, scanners=None):
        self._scanners = scanners if scanners is not None else (
            [_scan_shortcuts, _scan_uwp, _scan_registry, _scan_known] if _WIN else [])
        self._entries: list[AppEntry] = []
        self._built = 0.0
        self._lock = threading.Lock()
        self._warming = False
        self._miss_refresh = 0.0

    def refresh(self, force: bool = False) -> None:
        with self._lock:
            if not force and self._entries and time.time() - self._built < self.TTL:
                return
            entries: list[AppEntry] = []
            for sc in self._scanners:
                try:
                    entries += sc()
                except Exception as e:
                    print(f"[AppIndex] scanner {getattr(sc, '__name__', sc)} failed: {e}")
            self._entries, self._built = entries, time.time()
            print(f"[AppIndex] indexed {len(entries)} launchable items")

    def warm(self) -> None:
        """Build the index in the background (called at start-up)."""
        if self._warming or not self._scanners:
            return
        self._warming = True
        threading.Thread(target=lambda: (self.refresh(), setattr(self, "_warming", False)), daemon=True, name="AppIndexWarm").start()

    @property
    def entries(self) -> list[AppEntry]:
        self.refresh()
        return list(self._entries)

    MISS_REFRESH_GAP = 120.0

    def find(self, query: str, limit: int = 5, refresh_on_miss: bool = True) -> list[tuple[float, AppEntry]]:
        res = rank(query, self.entries, limit)
        # A miss may mean the app was just installed, so the catalogue is scanned again (about 3 s). Not for names that
        # are websites ("YouTube", "Instagram"), and not more than once every two minutes.
        now = time.time()
        if (not res and refresh_on_miss and self._entries and now - self._built > 30
                and now - self._miss_refresh > self.MISS_REFRESH_GAP):
            self._miss_refresh = now
            self.refresh(force=True)
            res = rank(query, self._entries, limit)
        return res


INDEX = AppIndex()


def launch(entry: AppEntry) -> tuple[bool, str]:
    try:
        if entry.kind == "uwp":
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + entry.target], **_NOWIN)
        elif entry.kind in ("lnk", "uri"):
            os.startfile(entry.target)                        # type: ignore[attr-defined]
        elif entry.kind == "exe":
            subprocess.Popen([entry.target] + (shlex.split(entry.args, posix=False) if entry.args else []),
                             cwd=str(Path(entry.target).parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_NOWIN)
        else:
            return False, f"unknown kind {entry.kind}"
        return True, "ok"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


# ═════════════════════════════════════════════════════════════════════════════
#  Browsers
# ═════════════════════════════════════════════════════════════════════════════
_BROWSERS = {
    "chrome":  ("chrome.exe",   [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
                                 r"%LocalAppData%\Google\Chrome\Application\chrome.exe"]),
    "edge":    ("msedge.exe",   [r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"]),
    "firefox": ("firefox.exe",  [r"%ProgramFiles%\Mozilla Firefox\firefox.exe", r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe"]),
    "brave":   ("brave.exe",    [r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe", r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe"]),
    "opera":   ("opera.exe",    [r"%LocalAppData%\Programs\Opera\opera.exe", r"%ProgramFiles%\Opera\opera.exe"]),
}
_PROGID = {"chromehtml": "chrome", "msedgehtm": "edge", "firefoxurl": "firefox", "bravehtml": "brave", "operastable": "opera"}
_BROWSER_ALIASES = {"google chrome": "chrome", "chrome": "chrome", "microsoft edge": "edge", "edge": "edge",
                    "firefox": "firefox", "mozilla firefox": "firefox", "brave": "brave", "opera": "opera"}


def progid_to_browser(progid: str) -> str:
    p = (progid or "").lower()
    for k, v in _PROGID.items():
        if p.startswith(k):
            return v
    return ""


def find_browser(name: str) -> str | None:
    name = _BROWSER_ALIASES.get((name or "").lower().strip(), (name or "").lower().strip())
    if name not in _BROWSERS:
        return None
    exe, paths = _BROWSERS[name]
    if _WIN:
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\\" + exe) as k:
                        p = str(winreg.QueryValueEx(k, "")[0]).strip('"')
                        if os.path.exists(p):
                            return p
                except OSError:
                    continue
        except Exception:
            pass
        for p in paths:
            full = os.path.expandvars(p)
            if os.path.exists(full):
                return full
        return None
    return shutil.which({"chrome": "google-chrome", "edge": "microsoft-edge", "firefox": "firefox",
                         "brave": "brave-browser", "opera": "opera"}[name]) or (
        shutil.which("chromium") if name == "chrome" else None)


def default_browser() -> str:
    if not _WIN:
        return ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"SOFTWARE\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k:
            return progid_to_browser(str(winreg.QueryValueEx(k, "ProgId")[0]))
    except Exception:
        return ""


def choose_browser(preferred: str = "auto") -> tuple[str, str | None]:
    """-> (name, exe path). Honours an explicit choice; 'auto' = Chrome when installed (users who have it
    almost always mean it), else the system default, else Edge."""
    pref = _BROWSER_ALIASES.get((preferred or "auto").lower(), (preferred or "auto").lower())
    order = [pref] if pref in _BROWSERS else []
    if pref in ("auto", "default", "browser", ""):
        order += ["chrome", default_browser(), "edge", "firefox", "brave"]
    for name in order:
        if name:
            p = find_browser(name)
            if p:
                return name, p
    return "", None


# Chromium browsers with several profiles open on a "Who's using Chrome?" picker. Until someone clicks a face, nothing
# JARVIS opened is on screen (on 18 Dec 2026 the screen agent spent 141 s clicking at that picker). Naming the profile
# on the command line skips the picker: the last one used, or the one the user asked for.
_PROFILE_ROOTS = {"chrome": r"%LocalAppData%\Google\Chrome\User Data", "edge": r"%LocalAppData%\Microsoft\Edge\User Data",
                  "brave": r"%LocalAppData%\BraveSoftware\Brave-Browser\User Data"}


def browser_profiles(name: str) -> tuple[list[tuple[str, str]], str]:
    """([(folder, display name), ...], last used folder) for a Chromium browser; ([], '') when unknown."""
    root = _PROFILE_ROOTS.get(_BROWSER_ALIASES.get((name or "").lower(), (name or "").lower()))
    if not root or not _WIN:
        return [], ""
    try:
        state = json.loads((Path(os.path.expandvars(root)) / "Local State").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], ""
    prof = state.get("profile") or {}
    out = []
    for folder, info in (prof.get("info_cache") or {}).items():
        if not re.fullmatch(r"Default|Profile [0-9]{1,5}",folder) or not isinstance(info,dict):
            continue
        info = info or {}
        label = str(info.get("gaia_given_name") or info.get("name") or folder)
        out.append((folder, label))
        if info.get("name") and info.get("name") != label:
            out.append((folder, str(info["name"])))
    return out, str(prof.get("last_used") or "")


def profile_folder(browser: str, wanted: str = "") -> str:
    """The profile folder to start the browser in. '' = let the browser decide (one profile, or nothing known).
    With `wanted`, only a profile whose display name matches it; '' if none does."""
    profiles, last = browser_profiles(browser)
    if wanted:
        w = re.sub(r"\s+", " ", wanted.strip().lower())
        exact = [f for f, label in profiles if label.lower() == w]
        loose = [f for f, label in profiles if w and (w in label.lower() or label.lower() in w)]
        hits = list(dict.fromkeys(exact or loose))
        return hits[0] if len(hits) == 1 else ""
    folders = {f for f, _ in profiles}
    if len(folders) < 2:
        return ""
    return last if last in folders else ""


def browser_command(name: str, path: str, *extra: str, profile: str = "") -> list[str]:
    from core.profiles import resolve
    folder = resolve(name, profile) if (profile or name in _PROFILE_ROOTS) else ""
    if profile and not folder:
        raise ValueError("Unresolved browser profile")
    return [path, *( [f"--profile-directory={folder}"] if folder else []), *extra]


def open_url(url: str, browser: str = "auto", profile: str = "") -> tuple[bool, str]:
    """Open a URL in the chosen browser. -> (ok, browser name used)."""
    name, path = choose_browser(browser)
    if profile and not path:
        return False, name
    try:
        if path:
            subprocess.Popen(browser_command(name, path, url, profile=profile),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **_NOWIN)
            return True, name
        return bool(webbrowser.open(url)), "default browser"
    except Exception as e:
        print(f"[AppIndex] open_url failed: {e}")
        if profile:
            return False, name
        try:
            return bool(webbrowser.open(url)), "default browser"
        except Exception:
            return False, ""
