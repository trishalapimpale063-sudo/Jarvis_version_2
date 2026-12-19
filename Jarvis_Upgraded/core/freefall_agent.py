"""core/freefall_agent.py — Freefall mode: the real Freefall agent drives the whole desktop for JARVIS.

Freefall (github.com/walidboulanouar/freefall, MIT) is cloned UNMODIFIED in ./freefall (release v0.3.0) and installed in
its own environment ./freefall_env. Its `freefall run` command is a complete computer-use agent that runs on Windows:
it captures the screen, plans with a vision model, and acts with the real mouse and keyboard (SendInput), with its own
safety gate and its own stop switch (Esc twice).

"Initialize my free fall" turns Freefall mode on. From then on JARVIS keeps listening as usual, and every request to do
something on the computer goes to Freefall instead of JARVIS's own desktop tools, one task after another:
"open Chrome and search the weather, then open Notepad and write hello" is one task for Freefall's planner; a second
request while it works waits its turn. "Stop free fall" ends the mode; "cancel this task" stops only the current one.

When Freefall asks before sending, deleting, paying or entering credentials, JARVIS shows its own confirmation card
(core/confirm.py) and answers Freefall's [y/N] prompt with the owner's click; no answer is a no.
Your AI key is handed to the Freefall process in its environment only, never written to a file or a log.
Settings, config/api_keys.json → "freefall": {"provider": "gemini:gemini-3.1-flash-lite", "decider": "local",
"max_turns": 25}.
"""
from __future__ import annotations

import collections
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "freefall"
EXE = ROOT / "freefall_env" / "Scripts" / ("freefall.exe" if os.name == "nt" else "freefall")
RUNS = ROOT / "logs" / "freefall-runs"
MAX_QUEUE = 8
DEFAULTS = {"provider": "", "decider": "local", "max_turns": 25, "fps": 4}
GEMINI_MODEL = "gemini-3.1-flash-lite"           # Freefall's own example model: about 1 s to the first action
CONFIRM_WAIT = 55.0                              # Freefall answers "no" by itself after 60 s

# Tools that act on the desktop. In Freefall mode they are never run by JARVIS: the request goes to Freefall, so
# there is exactly one thing moving the mouse.
DESKTOP_TOOLS = {
    "open_app", "open_application", "ui_task", "click_element", "type_text", "press_key", "scroll",
    "computer_control", "windows_control", "desktop_control", "desktop_skill", "browser_control", "navigate_browser",
    "click_browser_element", "fill_browser_field", "play_media", "youtube_video", "switch_window", "task_executor",
    "send_message", "file_controller", "open_file", "open_found_file", "email_control", "compose_email", "send_email",
    "computer_settings", "air_cursor",
}

_PRE = r"^\W*(?:(?:hey|ok|okay)[,\s]+)?(?:jarvis[,.\s]+)?(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?(?:just\s+)?"
_NAME = r"(?:my\s+|the\s+)?free\s?-?fall(?:\s+(?:mode|agent|session))?"
_START = re.compile(_PRE + r"(?:initiali[sz]e|start|open|launch|run|begin|turn\s+on|switch\s+on|enable|activate|"
                    r"go\s+into|enter|use|wake\s+up)\s+" + _NAME + r"\s*(?:now|please)?\W*$", re.I)
_STOP = re.compile(_PRE + r"(?:stop|end|close|exit|quit|turn\s+off|switch\s+off|disable|deactivate|leave)\s+" + _NAME +
                   r"\s*(?:now|please)?\W*$", re.I)
_STATUS = re.compile(_PRE + r"(?:free\s?-?fall\s+(?:status|progress)|(?:is\s+)?free\s?-?fall\s+(?:on|running)|"
                     r"what\s+is\s+free\s?-?fall\s+doing)\W*$", re.I)
_CANCEL = re.compile(_PRE + r"(?:cancel|stop|abort)\s+(?:the\s+|this\s+|that\s+)?(?:current\s+)?(?:free\s?-?fall\s+)?task\W*$",
                     re.I)

_STEP = re.compile(r"^\[\s*[\d.]+\]\s+cmd\s+[\d.]+\s+(?P<what>.+)$")
_RESULT = re.compile(r"^\[\s*[\d.]+\]\s+result:\s*(?P<what>.+)$")
_ERROR = re.compile(r"^(?:error|refusing|aborted)\b[:\s]*(?P<what>.+)$", re.I)
_PROMPT = re.compile(r"\[confirm\]\s*(?P<what>.+?)\s*Run it\?\s*\[y/N\]\s*$", re.S)


class Reply(str):
    """A Freefall sentence for the user that carries its own outcome: "success", "failed" or "needs_input".

    JARVIS reads a plain tool sentence for words such as "tell me" or "could not" and calls it a failure. A "failed"
    start made the voice model retry and then go back to its own tools while Freefall was on (seen 2026-12-18 07:01),
    so Freefall's replies say what happened instead of being guessed from their words.
    """
    status = "success"

    def __new__(cls, text: str, status: str = "success"):
        reply = super().__new__(cls, text)
        reply.status = status
        return reply


def result(tool: str, reply):
    """The ToolResult for a Freefall reply: its own status, never one guessed from the words (the task text is the
    owner's, and may say anything)."""
    from core.tool_result import ErrorKind, Status, ToolResult
    if not isinstance(reply, Reply):
        return ToolResult.from_output(tool, reply)
    if reply.status == "failed":
        return ToolResult.failure(tool, str(reply), ErrorKind.VALIDATION)
    if reply.status == "needs_input":
        return ToolResult(tool=tool, status=Status.NEEDS_INPUT, output=str(reply))
    return ToolResult(tool=tool, status=Status.SUCCESS, output=str(reply))


def command(text: str):
    """("start" | "stop" | "status" | "cancel", "") for a Freefall control phrase; otherwise None."""
    t = " ".join((text or "").split())
    for rx, action in ((_START, "start"), (_STOP, "stop"), (_STATUS, "status"), (_CANCEL, "cancel")):
        if rx.match(t):
            return action, ""
    return None


def problem() -> str:
    """'' when Freefall is installed here; otherwise what is missing, in plain words."""
    if not (REPO / "pyproject.toml").is_file():
        return "The Freefall repo is missing from the JARVIS folder. Run tools\\install_freefall.ps1 to install it."
    if not EXE.is_file():
        return "Freefall is not installed in freefall_env. Run tools\\install_freefall.ps1 to install it."
    return ""


def _settings() -> dict:
    out = dict(DEFAULTS)
    try:
        from memory import config_manager as cfg
        saved = cfg.get_pref("freefall", {}) or {}
        if isinstance(saved, dict):
            out.update({k: v for k, v in saved.items() if k in DEFAULTS})
    except Exception:
        pass
    return out


def model_and_keys() -> tuple[str, dict]:
    """(Freefall provider spec, environment keys) from the owner's JARVIS keys. ("", {}) when none can see the screen."""
    from memory import config_manager as cfg
    chosen = str(_settings().get("provider") or "").strip()
    keys = {"gemini": cfg.get_api_key("gemini"), "openai": cfg.get_api_key("openai"),
            "anthropic": cfg.get_api_key("anthropic")}
    env = {f"{name.upper()}_API_KEY": key for name, key in keys.items() if key}
    if chosen:
        return chosen, env
    if keys["gemini"]:
        return f"gemini:{GEMINI_MODEL}", env
    if keys["openai"]:
        from core import llm_router
        return "openai:" + llm_router.pick_models("openai", "fast", cached_only=True)[0], env
    if keys["anthropic"]:
        from core.providers import anthropic_provider
        return "anthropic:" + anthropic_provider.configured_models()["fast"], env
    return "", {}


class Agent:
    def __init__(self):
        self._lock = threading.RLock()
        self.active = False
        self.queue: collections.deque = collections.deque()
        self.current = ""
        self.proc: subprocess.Popen | None = None
        self._worker: threading.Thread | None = None
        self._wake = threading.Event()
        self._cancelled = False
        self._last = ("", 0.0)
        self.history: list[dict] = []
        self.log: Callable[[str], None] = print
        self.notice: Callable[[str], None] = lambda text: None
        self.speak: Callable[[str], None] = lambda text: None
        self.confirm: Callable[[str], bool] = self._confirm_card
        self.changed: Callable[[bool], None] = lambda on: None

    def configure(self, log=None, notice=None, speak=None, confirm=None, changed=None) -> None:
        for name, fn in (("log", log), ("notice", notice), ("speak", speak), ("confirm", confirm), ("changed", changed)):
            if fn is not None:
                setattr(self, name, fn)

    # ── the mode ───────────────────────────────────────────────────────────────────────────────────────────────
    def start(self) -> Reply:
        missing = problem()
        if missing:
            return Reply(missing, "failed")
        spec, _env = model_and_keys()
        if not spec:
            return Reply("Freefall needs a Gemini, OpenAI or Claude key to see the screen. Add one in Settings → API KEYS.",
                         "failed")
        with self._lock:
            if self.active:
                return Reply("Freefall is already on. Say what to do on the computer.")
            self.active = True
            self._worker = threading.Thread(target=self._loop, daemon=True, name="freefall-agent")
            self._worker.start()
        self.changed(True)
        self.log(f"SYS: Freefall mode ON ({spec}). Tasks go to Freefall; Esc twice stops a task.")
        return Reply("Freefall is on. Say what to do on the computer, several things at once if you like; it uses the "
                     "real mouse and keyboard. Press Esc twice to stop a task, or say stop free fall to end.")

    def stop(self) -> Reply:
        with self._lock:
            if not self.active:
                return Reply("Freefall is not on.")
            self.active = False
            dropped = len(self.queue)
            self.queue.clear()
            self._wake.set()
        self.cancel_current(quiet=True)
        self.changed(False)
        self.log("SYS: Freefall mode OFF.")
        return Reply("Freefall is off." + (f" {dropped} waiting task(s) were dropped." if dropped else ""))

    def status(self) -> Reply:
        with self._lock:
            if not self.active:
                return Reply("Freefall is off. Say initialize my free fall to start it.")
            waiting = list(self.queue)
            doing = self.current
        text = f"Freefall is on. Working on: {doing}." if doing else "Freefall is on and waiting for a task."
        if waiting:
            text += f" Waiting: {len(waiting)} task(s)."
        return Reply(text)

    def submit(self, text: str, source: str = "voice") -> Reply:
        text = " ".join((text or "").split())[:1000]
        if not text:
            return Reply("What should Freefall do?", "needs_input")
        with self._lock:
            if not self.active:
                return Reply("Freefall is off. Say initialize my free fall first.", "failed")
            last, when = self._last
            if text.casefold() == last.casefold() and time.monotonic() - when < 20:
                return Reply("Freefall already has that task.")    # one utterance, several tool calls: one task
            if len(self.queue) >= MAX_QUEUE:
                return Reply(f"Freefall already has {MAX_QUEUE} tasks waiting. Say cancel this task or wait a moment.",
                             "failed")
            self._last = (text, time.monotonic())
            self.queue.append(text)
            position = len(self.queue) + (1 if self.current else 0)
            self._wake.set()
        self.log(f"SYS: Freefall task {'queued' if position > 1 else 'started'}: {text[:120]}")
        return Reply(f"Freefall is on it: {text}" if position <= 1 else
                     f"Freefall will do that next (task {position}): {text}")

    def cancel_current(self, quiet: bool = False) -> Reply:
        with self._lock:
            proc, task = self.proc, self.current
            self._cancelled = True
        if proc is None or proc.poll() is not None:
            return Reply("Freefall is not doing a task right now.")
        _terminate(proc)
        if not quiet:
            self.log(f"SYS: Freefall task cancelled: {task[:120]}")
        return Reply(f"Stopped the Freefall task: {task}. Anything already clicked or typed stays done.")

    # ── one task at a time ───────────────────────────────────────────────────────────────────────────────────
    def _loop(self) -> None:
        while True:
            self._wake.wait(1.0)
            with self._lock:
                if not self.active:
                    return
                if not self.queue:
                    self._wake.clear()
                    continue
                task = self.queue.popleft()
                self.current, self._cancelled = task, False
            try:
                outcome = self.run_task(task)
            except Exception as exc:
                outcome = {"ok": False, "summary": f"Freefall could not run: {type(exc).__name__}: {str(exc)[:160]}"}
            with self._lock:
                self.current = ""
                self.history.append({"task": task, **outcome, "at": time.time()})
                del self.history[:-20]
            self.notice(("✓ " if outcome.get("ok") else "✗ ") + "Freefall: " + outcome["summary"])
            self.speak(outcome["summary"])

    def command_line(self, task: str, spec: str) -> list[str]:
        s = _settings()
        return [str(EXE), "run", "--live", "--yes-live", "--provider", spec, "--decider", str(s["decider"]),
                "--text", task, "--max-turns", str(int(s["max_turns"])), "--fps", str(int(s["fps"])),
                "--runs-dir", str(RUNS), "--quiet"]

    def run_task(self, task: str, popen=subprocess.Popen) -> dict:
        spec, keys = model_and_keys()
        if not spec:
            return {"ok": False, "summary": "no AI key that can see the screen"}
        RUNS.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
        env.update(keys)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        started = time.monotonic()
        proc = popen(self.command_line(task, spec), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT, env=env, cwd=str(RUNS),
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with self._lock:
            self.proc = proc
        steps, result, errors = [], "", []
        try:
            for kind, text in _read(proc.stdout):
                if kind == "prompt":
                    ok = self._ask(text)
                    try:
                        proc.stdin.write(b"y\n" if ok else b"n\n")
                        proc.stdin.flush()
                    except OSError:
                        pass
                    continue
                m = _STEP.match(text)
                if m and not m.group("what").startswith("done"):
                    steps.append(m.group("what").strip())
                    self.log(f"SYS: Freefall · {m.group('what').strip()[:140]}")
                    continue
                m = _RESULT.match(text)
                if m:
                    result = m.group("what").strip()
                    continue
                m = _ERROR.match(text.strip())
                if m:
                    errors.append(text.strip()[:200])
        finally:
            code = proc.wait()
            with self._lock:
                self.proc = None
                cancelled = self._cancelled
        seconds = time.monotonic() - started
        if cancelled:
            return {"ok": False, "summary": f"cancelled “{task}” after {len(steps)} action(s).", "steps": steps}
        done = result.lower().startswith("done")
        what = result.split(":", 1)[-1].strip() if ":" in result else result
        if done and code == 0:
            return {"ok": True, "summary": f"{what or task} ({len(steps)} action(s), {seconds:.0f} s)", "steps": steps}
        why = what or (errors[-1] if errors else f"it stopped with code {code}")
        if code in (130, 3221225786):                        # Ctrl+C, or Esc twice reported as an interrupt
            why = "stopped by you"
        return {"ok": False, "summary": f"did not finish “{task}”: {why}", "steps": steps}

    def _ask(self, what: str) -> bool:
        self.log(f"SYS: Freefall asks: {what[:160]}")
        try:
            return bool(self.confirm(what))
        except Exception:
            return False

    @staticmethod
    def _confirm_card(what: str) -> bool:
        from core import confirm
        return confirm.ask_and_wait("freefall", "Freefall wants to: " + what[:110], what[:400],
                                    timeout=CONFIRM_WAIT, always=True)

    # ── JARVIS's own desktop tools step aside in Freefall mode ─────────────────────────────────────────────────
    def reroute(self, tool: str) -> Reply | None:
        """The answer for a desktop tool call while Freefall is on (the owner's own words go to Freefall), else None."""
        if not self.active or tool not in DESKTOP_TOOLS:
            return None
        from core.safety import turn
        words = turn.current()
        if words is None or not words.text.strip():
            return Reply("Freefall mode is on: say the task in your own words and Freefall will do it.", "needs_input")
        if command(words.text):
            return None                                       # a Freefall control phrase is not a task
        return self.submit(words.text, words.source)


def _read(stream):
    """Yield ("line", text) for each output line and ("prompt", what) for a [y/N] confirmation, which ends without a
    newline because Freefall waits for the answer on the same line."""
    buf = b""
    while True:
        chunk = stream.read1(4096) if hasattr(stream, "read1") else stream.read(1)
        if not chunk:
            break
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            text = line.decode("utf-8", "replace").rstrip("\r")
            if text.strip():
                yield "line", text
        tail = buf.decode("utf-8", "replace")
        m = _PROMPT.search(tail)
        if m:
            buf = b""
            yield "prompt", " ".join(m.group("what").split())
    if buf.strip():
        yield "line", buf.decode("utf-8", "replace").strip()


def _terminate(proc) -> None:
    """End a Freefall run at once and let go of any key it may have been holding."""
    try:
        proc.terminate()
        proc.wait(3)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    if os.name == "nt":
        try:
            import ctypes
            for vk in (0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5):   # shift, ctrl, alt, win
                ctypes.windll.user32.keybd_event(vk, 0, 0x0002, 0)                                  # key up only
        except Exception:
            pass


AGENT = Agent()
