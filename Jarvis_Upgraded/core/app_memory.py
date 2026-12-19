"""Local foreground-app totals. No history of individual events or window content."""
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import re
import sqlite3
import threading

# Deliberately use fixed names. An observed executable or window title never becomes a command.
APPS = {
    "chrome.exe": ("Google Chrome", "browser"), "msedge.exe": ("Microsoft Edge", "browser"),
    "firefox.exe": ("Firefox", "browser"), "brave.exe": ("Brave", "browser"),
    "opera.exe": ("Opera", "browser"), "vivaldi.exe": ("Vivaldi", "browser"),
    "notepad.exe": ("Notepad", "editor"), "notepad++.exe": ("Notepad++", "editor"),
    "code.exe": ("Visual Studio Code", "editor"), "cursor.exe": ("Cursor", "editor"),
    "sublime_text.exe": ("Sublime Text", "editor"), "pycharm64.exe": ("PyCharm", "editor"),
    "devenv.exe": ("Visual Studio", "editor"), "winword.exe": ("Microsoft Word", "office"),
    "excel.exe": ("Excel", "office"), "powerpnt.exe": ("PowerPoint", "office"),
    "onenote.exe": ("OneNote", "notes"), "obsidian.exe": ("Obsidian", "notes"),
    "notion.exe": ("Notion", "notes"), "acrord32.exe": ("Adobe Acrobat Reader", "reader"),
    "acrobat.exe": ("Adobe Acrobat", "reader"), "sumatrapdf.exe": ("SumatraPDF", "reader"),
    "calculatorapp.exe": ("Calculator", "utility"), "calc.exe": ("Calculator", "utility"),
    "mspaint.exe": ("Paint", "design"), "figma.exe": ("Figma", "design"),
    "photoshop.exe": ("Adobe Photoshop", "design"), "blender.exe": ("Blender", "design"),
    "canva.exe": ("Canva", "design"), "illustrator.exe": ("Illustrator", "design"),
    "vlc.exe": ("VLC", "player"), "spotify.exe": ("Spotify", "player"),
    "discord.exe": ("Discord", "chat"), "slack.exe": ("Slack", "chat"),
    "whatsapp.exe": ("WhatsApp", "chat"), "whatsapp.root.exe": ("WhatsApp", "chat"),
    "ms-teams.exe": ("Microsoft Teams", "chat"), "zoom.exe": ("Zoom", "chat"),
    "telegram.exe": ("Telegram", "chat"), "outlook.exe": ("Outlook", "mail"),
    "explorer.exe": ("File Explorer", "utility"), "postman.exe": ("Postman", "development"),
    "windowsterminal.exe": ("Windows Terminal", "development"), "githubdesktop.exe": ("GitHub Desktop", "development"),
}


class AppMemory:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.previous = None

    @contextmanager
    def db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=.5)
        try:
            conn.executescript("""
                PRAGMA secure_delete=ON;
                CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, tracking INTEGER);
                CREATE TABLE IF NOT EXISTS usage (app TEXT PRIMARY KEY, seconds INTEGER, visits INTEGER);
                CREATE TABLE IF NOT EXISTS switches (src TEXT, dst TEXT, n INTEGER, PRIMARY KEY(src,dst));
            """)
            with conn:
                yield conn
        finally:
            conn.close()

    def enabled(self):
        if not self.path.is_file():
            return False
        with self.lock, self.db() as db:
            return bool(db.execute("SELECT 1 FROM settings WHERE id=1 AND tracking=1").fetchone())

    def enable(self, value):
        with self.lock, self.db() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES(1,?)", (int(bool(value)),))
            self.previous = None

    def forget(self, app=None):
        with self.lock, self.db() as db:
            if app:
                db.execute("DELETE FROM usage WHERE app=?", (app,))
                db.execute("DELETE FROM switches WHERE src=? OR dst=?", (app, app))
            else:
                db.execute("DELETE FROM usage")
                db.execute("DELETE FROM switches")
            self.previous = None

    def observe(self, process, seconds):
        process = (process or "").casefold()
        with self.lock:
            if process not in APPS or not 1 <= seconds <= 30 or not self.path.is_file():
                self.previous = None
                return
            with self.db() as db:
                if not db.execute("SELECT 1 FROM settings WHERE id=1 AND tracking=1").fetchone():
                    self.previous = None
                    return
                changed = self.previous != process
                db.execute("""INSERT INTO usage VALUES(?,?,?) ON CONFLICT(app) DO UPDATE SET
                              seconds=seconds+excluded.seconds, visits=visits+excluded.visits""",
                           (process, int(seconds), int(changed)))
                if changed and self.previous:
                    db.execute("""INSERT INTO switches VALUES(?,?,1) ON CONFLICT(src,dst) DO UPDATE SET n=n+1""",
                               (self.previous, process))
            self.previous = process

    def top(self):
        if not self.path.is_file():
            return []
        with self.lock, self.db() as db:
            return [r for r in db.execute("SELECT * FROM usage ORDER BY seconds DESC, visits DESC, app")
                    if r[0] in APPS]

    def next_app(self, app):
        if not self.enabled():
            return None
        with self.lock, self.db() as db:
            rows = db.execute("SELECT dst,n FROM switches WHERE src=? AND n>=2 ORDER BY n DESC LIMIT 2", (app,)).fetchall()
        if rows and rows[0][0] in APPS and (len(rows) == 1 or rows[0][1] > rows[1][1]):
            return rows[0][0]

    def preferred(self, category):
        if not self.enabled():
            return None
        eligible = [r for r in self.top() if APPS[r[0]][1] == category and r[2] >= 2]
        if eligible and (len(eligible) == 1 or eligible[0][1] > eligible[1][1]):
            return APPS[eligible[0][0]][0]


memory = AppMemory(Path(__file__).resolve().parents[1] / "memory" / "app_usage.sqlite3")



class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def last_input() -> int:
    """GetTickCount() of the owner's last keyboard or mouse input (was in ultimate/assist_windows.py, now removed)."""
    info = _LastInput(ctypes.sizeof(_LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        raise OSError("GetLastInputInfo failed")
    return info.dwTime

def foreground():
    """Only read the process name of the foreground window on the interactive desktop."""
    if os.name != "nt":
        return None
    import ctypes
    import psutil
    import win32gui
    import win32process
    from anywhere.desktop import desktop_state
    try:
        idle = (ctypes.windll.kernel32.GetTickCount() - last_input()) & 0xffffffff
        if idle > 90_000 or desktop_state() != "online":
            return None
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd or win32gui.GetClassName(hwnd) in {"Progman", "WorkerW", "Shell_TrayWnd"}:
            return None
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid != os.getpid():
            return psutil.Process(pid).name().casefold()
    except Exception:
        return None


def duration(seconds):
    if seconds < 60:
        return f"{seconds}s"
    return f"{seconds // 3600}h {seconds % 3600 // 60}m" if seconds >= 3600 else f"{seconds // 60} min"


def command(text):
    t = text.strip(" .?!").casefold()
    if re.fullmatch(r"(?:what|which) (?:apps|applications|programs)(?: do i use| i use| have i used) (?:the )?most|"
                    r"(?:show |list )?(?:me )?my (?:most[- ]used apps|frequent apps|app usage)", t):
        rows = memory.top()
        if not rows:
            return "No app totals yet. Open App memory in the sidebar to check whether learning is on."
        return "**Most used on this laptop**\n\n" + "\n".join(
            f"- {APPS[app][0]} · {duration(seconds)} · {visits} visits" for app, seconds, visits in rows[:8])
    m = re.fullmatch(r"(?:please )?(open|launch|start|what is|what's) my (?:usual|preferred|most used) "
                     r"(browser|editor|notes app|media player|pdf reader)", t)
    if m:
        category = {"media player": "player", "pdf reader": "reader", "notes app": "notes"}.get(m[2], m[2])
        name = memory.preferred(category)
        if not name:
            return "I don't have a clear favorite yet. Check App memory or name the app."
        if m[1].startswith("what"):
            return f"Your usual {m[2]} is {name}, based on active time."
        return [("open_app", {"app_name": name})]
