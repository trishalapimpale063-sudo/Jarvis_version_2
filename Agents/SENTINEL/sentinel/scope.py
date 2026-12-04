"""Local read-only evidence. Request JSON cannot construct an authority."""

import ctypes
import hashlib
import os
import re
import stat
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .schemas import Status, TaskError

EXCLUDED = {
    ".git",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".work",
    "build",
    "dist",
    ".tox",
    ".idea",
    ".cache",
    ".ssh",
    ".aws",
    ".azure",
    ".gnupg",
}
SUFFIXES = {
    ".py",
    ".json",
    ".jsonl",
    ".toml",
    ".txt",
    ".md",
    ".ini",
    ".cfg",
    ".yaml",
    ".yml",
    ".xml",
    ".rules",
    ".gradle",
    ".kts",
    ".lock",
    ".env",
    ".js",
    ".ts",
    ".pem",
    ".properties",
}
KNOWN = {"pipfile", "metadata", "dockerfile"}
FINGERPRINT = re.compile(r"[0-9a-f]{64}\Z")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def denied():
    raise TaskError(
        "scope_denied", "The resource is outside the approved local evidence scope.", Status.BLOCKED
    )


def relative(name):
    if not isinstance(name, str) or len(name) > 512:
        denied()
    p = PureWindowsPath(name)
    parts = name.replace("\\", "/").split("/")
    if p.drive or p.root:
        denied()
    for s in parts:
        if (
            s in {"", ".", ".."}
            or s.lower() in EXCLUDED
            or s.rstrip(" .") != s
            or (os.name == "nt" and os.path.isreserved(s))
            or re.search(r'[:*?"<>|\x00-\x1f]', s)
            or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", s)
        ):
            denied()
    return "/".join(parts)


def supported(name):
    p = Path(name.lower())
    return p.suffix in SUFFIXES or p.name.startswith(".env") or p.name in KNOWN


def linked(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


@dataclass(frozen=True)
class Limits:
    files: int = 120
    file_bytes: int = 256_000
    total_bytes: int = 4_000_000
    entries: int = 3000
    findings: int = 96
    records: int = 800

    def __post_init__(self):
        maxima = {
            "files": 250,
            "file_bytes": 512_000,
            "total_bytes": 8_000_000,
            "entries": 8000,
            "findings": 96,
            "records": 3000,
        }
        for name, maximum in maxima.items():
            if type(getattr(self, name)) is not int or not 1 <= getattr(self, name) <= maximum:
                raise ValueError("Invalid assessment budget.")


class Budget:
    def __init__(self, limits, seconds, cancel=None):
        self.limits = limits or Limits()
        self.until = time.monotonic() + seconds
        self.cancel = cancel
        self.used = Counter()

    def check(self):
        if self.cancel and self.cancel.is_set():
            raise TaskError("cancelled", "Assessment cancelled.", Status.CANCELLED)
        if time.monotonic() >= self.until:
            raise TaskError("deadline", "Assessment deadline reached.", Status.PARTIAL)

    def charge(self, key, count=1):
        self.check()
        if self.used[key] + count > getattr(self.limits, key):
            raise TaskError(
                "resource_limit", "Assessment stopped at its " + key + " limit.", Status.PARTIAL
            )
        self.used[key] += count


def local_path(path):
    raw = os.fspath(path)
    if raw.startswith(("//", "\\\\")) or "://" in raw:
        denied()
    path = Path(os.path.abspath(raw))
    if os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) != 3:
        denied()
    for element in (*reversed(path.parents), path):
        if linked(element.lstat()):
            denied()
    return path


class Workspace:
    def __init__(self, directory):
        self.root = local_path(directory)
        if self.root == Path(self.root.anchor) or not self.root.is_dir():
            denied()

    def names(self, budget):
        pending = [self.root]
        while pending:
            folder = pending.pop()
            local_path(folder)
            children = []
            with os.scandir(folder) as rows:
                for row in rows:
                    budget.charge("entries")
                    if row.name.lower() in EXCLUDED or linked(row.stat(follow_symlinks=False)):
                        continue
                    child = Path(row.path)
                    if row.is_dir(follow_symlinks=False):
                        children.append(child)
                    elif row.is_file(follow_symlinks=False) and supported(row.name):
                        yield relative(child.relative_to(self.root).as_posix())
            pending.extend(reversed(sorted(children)))

    def read(self, name, maximum):
        path = local_path(self.root / relative(name))
        if not path.is_relative_to(self.root) or not stat.S_ISREG(path.lstat().st_mode):
            denied()
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        if os.name == "nt":
            fd = os.open(path, flags)
        else:
            # Pin each directory during traversal, rejecting links even during replacement.
            parts = Path(relative(name)).parts
            dfd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                for part in parts[:-1]:
                    nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dfd)
                    os.close(dfd)
                    dfd = nxt
                fd = os.open(parts[-1], flags | os.O_NOFOLLOW, dir_fd=dfd)
            finally:
                os.close(dfd)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                denied()
            if os.name == "nt":
                import msvcrt

                buf = ctypes.create_unicode_buffer(32768)
                n = ctypes.windll.kernel32.GetFinalPathNameByHandleW(
                    ctypes.c_void_p(msvcrt.get_osfhandle(fd)), buf, len(buf), 0
                )
                if not 0 < n < len(buf) or Path(buf.value.removeprefix("\\\\?\\")) != path:
                    denied()
            return stream.read(maximum + 1)


def evidence(ctx, selected, budget):
    workspace = getattr(ctx, "workspace", None)
    files = ctx.files
    names = selected if selected is not None else (workspace.names(budget) if workspace else files.keys())
    if selected is not None and (not isinstance(selected, list) or len(selected) > 250):
        denied()
    seen = set()
    for raw in names:
        budget.check()
        if not workspace or selected is not None:
            budget.charge("entries")
        name = relative(raw)
        if name in seen:
            continue
        seen.add(name)
        if not supported(name):
            if selected is not None:
                raise TaskError("file_type", "Unsupported document type.", Status.BLOCKED)
            continue
        budget.charge("files")
        limit = min(budget.limits.file_bytes, budget.limits.total_bytes - budget.used["total_bytes"])
        if name in files:
            blob = files[name]
        elif workspace:
            blob = workspace.read(name, limit)
        else:
            denied()
        if not isinstance(blob, bytes):
            denied()
        if len(blob) > limit:
            raise TaskError("resource_limit", "Evidence exceeds the remaining byte budget.", Status.PARTIAL)
        budget.charge("total_bytes", len(blob))
        yield name, blob
