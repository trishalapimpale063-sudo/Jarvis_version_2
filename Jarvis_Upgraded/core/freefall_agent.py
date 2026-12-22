"""Launch the existing Windows Freefall companion exactly as its D-drive shortcut does."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import re
import subprocess
import threading
import time

HOME = Path(r"D:\Freefall\freefall-windows")
PYTHON = HOME / ".venv/Scripts/pythonw.exe"
INSTANCE = "FreefallForWindows"

_PREFIX = (r"^\W*(?:(?:hey|ok|okay|hello|hi)[,\s]+)?(?:jarvis[,.\s]+)?"
           r"(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?(?:just\s+)?")
_NAME = r"(?:(?:my|the)\s+)?free[\s-]*fall(?:\s+(?:mode|agent|session|app))?"
_START = re.compile(_PREFIX + r"(?:initiali[sz]e|start|open|launch|run|begin|turn on|switch on|enable|activate|"
                    r"go into|enter|use|wake up)\s+" + _NAME + r"(?:\s+(?:now|please))?\W*$", re.I)
_STOP = re.compile(_PREFIX + r"(?:stop|end|close|exit|quit|turn off|switch off|disable|deactivate|leave)\s+" +
                   _NAME + r"(?:\s+(?:now|please))?\W*$", re.I)
_STATUS = re.compile(_PREFIX + r"(?:free[\s-]*fall (?:status|progress)|(?:is )?free[\s-]*fall (?:on|running))\W*$", re.I)


def command(text):
    words = " ".join((text or "").split())
    for pattern, action in ((_START, "start"), (_STOP, "stop"), (_STATUS, "status")):
        if pattern.fullmatch(words):
            return action, ""
    return None


def running():
    """Probe the companion's own single-instance pipe without opening its menu."""
    if os.name != "nt":
        return False
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    ready = kernel.WaitNamedPipeW("\\\\.\\pipe\\" + INSTANCE, 1)
    return bool(ready) or ctypes.get_last_error() in (121, 231)  # busy pipe


def launch():
    for path in (PYTHON, HOME / "freefall_windows/__main__.py",
                 HOME.parent / "freefall/.venv/Scripts/python.exe"):
        if not path.is_file():
            raise FileNotFoundError(f"Missing Freefall file at {path}")
    # Use Freefall's own environment and settings, not JARVIS's loaded Qt paths or keys.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("QT_", "QML", "PYTHON", "JARVIS_", "FREEFALL_"))
           and not k.upper().endswith(("_API_KEY", "_TOKEN"))}
    return subprocess.Popen([str(PYTHON), "-m", "freefall_windows"], cwd=str(HOME),
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def show_menu():
    """The app exposes its tray menu on a second connection. Let it handle Quit itself."""
    from PyQt6.QtNetwork import QLocalSocket
    socket = QLocalSocket()
    socket.connectToServer(INSTANCE)
    if not socket.waitForConnected(300):
        return False
    socket.write(b"show")
    socket.waitForBytesWritten(300)
    socket.disconnectFromServer()
    return True


class Companion:
    def __init__(self):
        self._lock = threading.RLock()
        self.active = False
        self.changed = lambda on: None
        self.notice = lambda message: None

    def start(self):
        with self._lock:
            if self.active:
                return "Freefall is already open or starting."
            try:
                process = None if running() else launch()
            except OSError as exc:
                return f"Could not open Freefall. {exc}"
            self.active = True
            self.changed(True)
            threading.Thread(target=self._watch, args=(process,), name="freefall-companion", daemon=True).start()
            return "Freefall is already open." if process is None else "Starting Freefall. Look for the small cursor."

    def _watch(self, process):
        # The virtual environment can use a launcher process. The pipe belongs to the actual window.
        opened = False
        try:
            while True:
                if running():
                    if not opened:
                        opened = True
                        self.notice("Freefall is open. Ctrl+Space pauses listening. Quit Freefall in the tray to return.")
                elif process is None or process.poll() is not None:
                    break
                time.sleep(.4)
        finally:
            with self._lock:
                self.active = False
                self.changed(False)
            if not opened:
                self.notice("The Freefall cursor did not start. Check the Freefall desktop shortcut.")

    def menu(self):
        if not self.active and not running():
            return "Freefall is not running."
        if show_menu():
            return "Choose Quit Freefall in the menu to close the cursor and return to JARVIS."
        return "Right-click the Freefall tray icon and choose Quit Freefall."

    def control(self, action):
        if action == "start":
            return self.start()
        if action == "stop":
            return self.menu()
        if action == "status":
            return "Freefall is running." if running() else ("Freefall is starting." if self.active else "Freefall is off.")
        return "Speak directly to the Freefall cursor after it opens."


AGENT = Companion()
