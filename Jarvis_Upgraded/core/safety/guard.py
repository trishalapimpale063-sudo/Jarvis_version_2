"""
core/safety/guard.py — the decision core/tool_runtime.invoke asks for before every tool call, and the filter it runs
on every result.

Before a call (check):
  REFUSE  a path the model must never touch (core/safety/file_policy.py), a path outside the user's allowed folders,
          a cloud metadata address.
  ASK     (always, even with confirmation cards switched off)
          - deleting, moving, renaming or overwriting something the user did not name in this turn;
          - more than `safety_bulk_threshold` files in one call;
          - any change at all after text that tried to give the AI orders was read in this turn;
          - opening an address on this computer or the local network the user did not name;
          - opening a protected file the user named exactly (it is theirs, but a yes is still needed).
  ALLOW   everything else, unchanged from before.

After a call (filter_output): keys and tokens are redacted, and text written as instructions to an AI is labelled so
the model treats it as data (core/safety/injection.py, core/safety/redaction.py).

The "did the user name it" test compares the target's own name and its folders with the user's words this turn, so
"clean my downloads folder" covers files in Downloads, and "tidy up" covers nothing.
Design adapted from the OpenJarvis security layer (https://github.com/open-jarvis/OpenJarvis, Apache License 2.0).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from core.safety import file_policy, injection, redaction, ssrf, turn

PATH_KEYS = ("path", "file_path", "filepath", "file", "filename", "source", "src", "destination", "dest", "target",
             "folder", "directory", "dir", "new_path", "old_path", "attachment", "attachments", "paths", "files",
             "workspace", "project_path", "output_path", "input_path", "save_path")
URL_KEYS = ("url", "link", "href", "website", "address", "page")
FILE_TOOLS_NAME_IS_PATH = {"file_controller", "file_finder", "open_file", "open_found_file", "file_processor", "move_file",
                           "rename_file", "create_folder"}

# action -> destructive, per tool ("*" = every call of that tool is destructive)
DESTRUCTIVE: dict[str, set[str]] = {
    "file_controller": {"delete", "move", "rename", "write"},
    "move_file": {"*"}, "rename_file": {"*"},
    "desktop_control": {"clean", "organize"},
    "file_processor": {"delete", "move", "rename", "overwrite"},
}
_GENERIC_ACTIONS = {"delete", "remove", "erase", "wipe", "purge", "overwrite"}
_SHORTCUTS = {"desktop", "downloads", "documents", "pictures", "music", "videos", "home"}
_GENERIC_SEGMENTS = {"", "home", "users", "user", "c:", "d:", "e:", "documents and settings", "appdata", "local", "roaming",
                     "tmp", "temp", "var", "mnt", "media", "private", "volumes"}


@dataclass
class Verdict:
    action: str = "allow"            # allow | ask | refuse
    reason: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def allow(self) -> bool:
        return self.action == "allow"


def _bulk_threshold() -> int:
    try:
        from memory.config_manager import get_pref
        return max(1, int(get_pref("safety_bulk_threshold", 5)))
    except Exception:
        return 5


def _strings(v) -> list[str]:
    if isinstance(v, str):
        return [v] if v.strip() else []
    if isinstance(v, (list, tuple)):
        return [x for x in v if isinstance(x, str) and x.strip()]
    return []


def paths_in(tool: str, params: dict) -> list[str]:
    out: list[str] = []
    for k in PATH_KEYS:
        out += _strings(params.get(k))
    if tool in FILE_TOOLS_NAME_IS_PATH:
        names = _strings(params.get("name"))
        out += names
        base = params.get("path")
        if isinstance(base, str) and base.strip():
            out += [os.path.join(base, n) for n in names]
    return out


def targets_in(tool: str, params: dict) -> list[str]:
    """What a call acts on, for the "did the user name it" test: a file tool's path + name is one target, not two."""
    names = _strings(params.get("name")) if tool in FILE_TOOLS_NAME_IS_PATH else []
    base = params.get("path") if isinstance(params.get("path"), str) else ""
    if names and base.strip():
        out = [os.path.join(base, n) for n in names]
        for k in PATH_KEYS:
            if k != "path":
                out += _strings(params.get(k))
        return out
    return paths_in(tool, params)


def urls_in(params: dict) -> list[str]:
    out: list[str] = []
    for k in URL_KEYS:
        out += [u for u in _strings(params.get(k)) if "://" in u or "." in u or u.startswith("localhost")]
    return out


def _segments(path: str) -> list[str]:
    return [s for s in re.split(r"[\\/]+", path.strip().strip('"').lower()) if s]


def _home_names() -> set[str]:
    home = os.path.expanduser("~")
    return {s for s in _segments(home)}


def named_by_user(target: str, said: str) -> bool:
    """The target, or one of its own folders, appears in the user's words this turn."""
    said = (said or "").lower().replace("\\", "/")
    if not said:
        return False
    norm = target.strip().strip('"').lower().replace("\\", "/")
    if norm and norm in said:
        return True
    segs = _segments(target)
    skip = _GENERIC_SEGMENTS | _home_names()
    for s in segs:
        stem = s.rsplit(".", 1)[0] if "." in s[1:] else s
        for word in {s, stem}:
            if len(word) >= 3 and word not in skip and re.search(rf"(?<![\w]){re.escape(word)}(?![\w])", said):
                return True
    return False


def is_destructive(tool: str, params: dict) -> bool:
    action = str(params.get("action") or "").lower().strip()
    acts = DESTRUCTIVE.get(tool)
    if acts is not None:
        return "*" in acts or action in acts
    return action in _GENERIC_ACTIONS and bool(paths_in(tool, params))


def check(tool: str, params: dict | None, level: int = 1) -> Verdict:
    params = params or {}
    paths = paths_in(tool, params)
    urls = urls_in(params)
    t = turn.current()
    said = t.text if t else ""
    trusted = turn.trusted_reason()

    file_urls = []
    for u in urls:
        res = ssrf.check_url(u)
        if res is None:
            continue
        kind, why = res
        if kind == "refuse":
            return Verdict("refuse", f"I did not open {u}: {why}.")
        if kind == "file":
            file_urls.append(why)
        elif kind == "ask" and t is not None and not trusted:
            host = re.sub(r"^[a-z]+://", "", u.lower()).split("/")[0].split(":")[0]
            if host not in said.lower():
                return Verdict("ask", f"This opens {u}, and {why}.")

    for p in paths + file_urls:
        why = file_policy.sensitive_reason(p)
        if why:
            if t is not None and not trusted and named_by_user(p, said) and _exact_name(p, said):
                return Verdict("ask", f"{p} is protected because {why}. You named it, so I need your yes.")
            return Verdict("refuse", f"I did not use {p}: {why}. AI tools are never given passwords, keys or tokens. "
                                     "If you need it, open it yourself.")
        if file_policy.outside_allowed(p):
            return Verdict("refuse", f"I did not use {p}: it is outside the folders you allowed JARVIS to use "
                                     "(Settings: safety_allowed_folders).")

    if trusted or t is None:
        return Verdict()

    lists = [params.get(k) for k in PATH_KEYS if isinstance(params.get(k), (list, tuple))]
    if any(len(v) > _bulk_threshold() for v in lists):
        return Verdict("ask", f"This changes {max(len(v) for v in lists)} files in one go.")

    if level >= 2 and t.tainted:
        return Verdict("ask", "Earlier in this request I read content that tried to give me orders "
                              f"({', '.join(t.taint_reasons)}). I will only change anything if you say so.")

    if is_destructive(tool, params):
        targets = targets_in(tool, params) or [str(params.get("path") or "")]
        unnamed = [p for p in targets if p and not named_by_user(p, said)]
        if unnamed:
            action = str(params.get("action") or tool).replace("_", " ")
            return Verdict("ask", f"You did not name {unnamed[0]} in your request, so I need a yes before I {action} it.")
    return Verdict()


def _exact_name(path: str, said: str) -> bool:
    segs = _segments(path)
    return bool(segs) and segs[-1] in (said or "").lower()


def filter_output(tool: str, output):
    """Redact secrets and label instructions hidden in tool output. Non-text output is returned unchanged."""
    if not isinstance(output, str) or not output:
        return output
    text, kinds = redaction.redact(output)
    if kinds:
        text = f"[JARVIS safety] Removed {', '.join(kinds)} from this result.\n" + text
    found = injection.scan(text)
    if not found.clean:
        turn.taint(f"{', '.join(h.replace('_', ' ') for h in found.hits)} in {tool} output")
        text = injection.banner(found) + text
    return text
