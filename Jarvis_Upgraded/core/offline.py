"""Offline routing signal and lifecycle of the desktop's own loopback Ollama process."""
from __future__ import annotations

import atexit
import ctypes
import os
from pathlib import Path
import socket
import subprocess
import threading
import time


class _Hint(ctypes.Structure):
    # NL_NETWORK_CONNECTIVITY_HINT from nldef.h
    _fields_ = [("level", ctypes.c_int), ("cost", ctypes.c_int),
                ("approaching", ctypes.c_ubyte), ("over", ctypes.c_ubyte), ("roaming", ctypes.c_ubyte)]


def connectivity() -> bool | None:
    """Windows' aggregate hint, including Ethernet and tethering. No outbound probe."""
    if os.name == "nt":
        try:
            hint = _Hint()
            if ctypes.windll.iphlpapi.GetNetworkConnectivityHint(ctypes.byref(hint)) == 0:
                if hint.level in (1, 2, 4):  # none, LAN only or captive portal
                    return False
                if hint.level == 3:
                    return True
        except (AttributeError, OSError):
            pass
    return None


_lost_until = 0.


def note_connection(reachable: bool):
    global _lost_until
    # An isolated failure to reach the Live service is not proof all providers are down.
    _lost_until = 0. if reachable else time.monotonic() + 7.


def disconnected() -> bool:
    hint = connectivity()
    return hint is False or (hint is None and time.monotonic() < _lost_until)


def installation() -> tuple[Path, Path] | None:
    if os.name != "nt":
        return None
    for path in (Path(r"D:\Ollama\ollama.exe"),
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe",
                 Path(os.environ.get("ProgramFiles", "")) / "Ollama/ollama.exe"):
        if not path.is_absolute() or not path.is_file():
            continue
        default = path.parent / "models" if (path.parent / "models").is_dir() else Path.home() / ".ollama/models"
        models = Path(os.getenv("OLLAMA_MODELS") or default)
        if models.is_absolute() and (models / "manifests").is_dir():
            return path, models
    return None


def listening():
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=.12):
            return True
    except OSError:
        return False


_lock = threading.Lock()
_owned = None
_next_start = 0.


def start(timeout=6., cancel=None) -> bool:
    """Start an installed server only on demand. Never pull or install a model."""
    global _owned, _next_start
    if os.getenv("JARVIS_LOCAL_AI_DISCOVERY") == "0" or timeout <= 0:
        return False
    end = time.monotonic() + timeout
    if not _lock.acquire(timeout=timeout):
        return False
    try:
        if cancel is not None and cancel.is_set():
            return False
        if listening():
            return True
        if _owned is None or _owned.poll() is not None:
            package = installation()
            if not package or time.monotonic() < _next_start:
                return False
            exe, models = package
            env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE",
                   "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PATH", "HOMEDRIVE", "HOMEPATH") if k in os.environ}
            env.update(OLLAMA_MODELS=str(models), OLLAMA_HOST="127.0.0.1:11434", OLLAMA_NO_CLOUD="1",
                       OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_NUM_PARALLEL="1", OLLAMA_KEEP_ALIVE="5m")
            _next_start = time.monotonic() + 12.
            _owned = subprocess.Popen([str(exe), "serve"], cwd=exe.parent, env=env, shell=False,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        while time.monotonic() < end and _owned.poll() is None:
            if cancel is not None and cancel.is_set():
                break
            if listening():
                return True
            time.sleep(.06)
        return False
    except OSError:
        return False
    finally:
        _lock.release()


def shutdown():
    """Leave any Ollama that was already running alone."""
    global _owned
    with _lock:
        proc, _owned = _owned, None
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.)
            except (OSError, subprocess.TimeoutExpired):
                pass


atexit.register(shutdown)
