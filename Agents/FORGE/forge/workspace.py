"""Bounded access to regular workspace files. No traversal of links or device paths."""

import hashlib
import os
import re
import stat
import threading
import time
from pathlib import Path, PurePosixPath, PureWindowsPath

from .schemas import Status, TaskError

SOURCE = {
    ".py",
    ".pyi",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".css",
    ".html",
    ".sql",
    ".kt",
    ".kts",
    ".java",
    ".go",
    ".rs",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
    ".md",
    ".txt",
    ".lock",
    ".xml",
    ".cfg",
    ".ini",
}
EDITABLE = {".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".html", ".sql", ".kt", ".md"}
CACHE = {
    "node_modules",
    "build",
    "dist",
    "target",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".gradle",
    ".next",
    ".venv",
    "venv",
    "vendor",
    "coverage",
    "site-packages",
}
BACKUP = {"backup", "backups", "archive", "archives"}
PRIVATE = {
    "secrets",
    "credentials",
    "memory",
    "memories",
    "keys",
    "certs",
    "logs",
    "userdata",
    "user_data",
    "private",
    "personal",
    "signing",
    "cookies",
}
SECRET_NAME = re.compile(
    r"(^|[._-])(secret(s)?|credential(s)?|passwd|password|tokens?|private[-_]?key|api[-_]?key)([._-]|$)|^id_(rsa|dsa|ed25519)|\.(pem|key|pfx|p12|jks|keystore|kdbx)$",
    re.I,
)
SECRET = re.compile(
    r"-----BEGIN [^\n]*PRIVATE KEY-----|(?:sk-[\w-]{15,}|gh[pousr]_\w{14,}|AKIA[A-Z0-9]{16}|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,})|(?:password|secret|(?:api[_-]?)?key|token|authorization)\s*['\"]?\s*[:=]\s*['\"](?:[^'\"\n]{4,})['\"]|://[^\s/:]+:[^\s/@]+@",
    re.I,
)
MAX_FILE = 256 * 1024
MAX_ENTRIES = 16000
MAX_SCAN_BYTES = 12 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def denied(message):
    return TaskError("workspace_boundary", message, Status.BLOCKED)


def parts(name):
    if not isinstance(name, str) or not name or len(name) > 512 or "\\" in name or ":" in name:
        raise denied("Supply a workspace-relative path using forward slashes.")
    pieces = name.split("/")
    for item in pieces:
        if (
            item in {"", ".", ".."}
            or item.endswith((" ", "."))
            or PureWindowsPath(item).is_reserved()
            or re.search(r'[<>"|?*\x00-\x1f\x7f]', item)
        ):
            raise denied("Invalid workspace path component.")
    return pieces


def private(item):
    return item.lower() in PRIVATE or bool(SECRET_NAME.search(item)) or item.lower().startswith(".env")


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def check_chain(path):
    for node in (*reversed(path.parents), path):
        if linked(node.lstat()):
            raise denied("Links and junctions are outside the workspace policy.")


class Budget:
    def __init__(self, seconds=60, cancel=None):
        self.end = time.monotonic() + seconds
        self.cancel = cancel
        self.stop = threading.Event()

    def check(self):
        if self.stop.is_set() or (self.cancel is not None and self.cancel.is_set()):
            raise TaskError("cancelled", "Task cancelled.", Status.CANCELLED)
        if time.monotonic() >= self.end:
            raise TaskError("timeout", "Task deadline reached.", Status.PARTIAL)


class Workspace:
    def __init__(self, root, budget=None):
        if not root:
            raise denied("The host must select a workspace.")
        self.root = Path(root).absolute()
        check_chain(self.root)
        if not self.root.is_dir() or self.root == self.root.parent:
            raise denied("Select a project directory.")
        self.budget = budget or Budget()
        self.limits = []
        self.bytes_read = 0

    def path(self, name, storage=False):
        self.budget.check()
        pieces = parts(name)
        if any(
            private(p)
            or (p.startswith(".") and not (storage and p.lower() in CACHE))
            or (not storage and p.lower() in CACHE | BACKUP)
            for p in pieces
        ):
            raise denied("The path is protected or excluded.")
        target = self.root.joinpath(*pieces)
        check_chain(target)
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise denied("Only regular files with a single link are eligible.")
        return target

    def read(self, name, limit=MAX_FILE, storage=False):
        path = self.path(name, storage)
        before = path.lstat()
        if before.st_size > limit or self.bytes_read + before.st_size > MAX_SCAN_BYTES:
            raise TaskError("read_limit", "File or task byte budget reached.", Status.PARTIAL)
        with path.open("rb") as f:
            opened = os.fstat(f.fileno())
            if not os.path.samestat(before, opened) or opened.st_nlink != 1:
                raise denied("The file changed during inspection.")
            data = f.read(limit + 1)
            after = os.fstat(f.fileno())
        if len(data) != before.st_size or (before.st_mtime_ns, before.st_size) != (
            after.st_mtime_ns,
            after.st_size,
        ):
            raise denied("The file changed during inspection.")
        self.bytes_read += len(data)
        return data

    def storage_hash(self, name, expected_size):
        path = self.path(name, storage=True)
        info = path.lstat()
        if info.st_size != expected_size:
            raise denied("Size changed during duplicate inspection.")
        result = hashlib.sha256()
        with path.open("rb") as f:
            opened = os.fstat(f.fileno())
            if not os.path.samestat(opened, info) or opened.st_nlink != 1:
                raise denied("File changed during duplicate inspection.")
            remaining = expected_size
            while remaining:
                self.budget.check()
                block = f.read(min(262144, remaining))
                if not block:
                    raise denied("Truncated while hashing.")
                result.update(block)
                remaining -= len(block)
            if f.read(1) or os.fstat(f.fileno()).st_mtime_ns != opened.st_mtime_ns:
                raise denied("File changed while hashing.")
        return result.hexdigest()

    def source(self, name):
        if PurePosixPath(name).suffix.lower() not in SOURCE:
            raise denied("Unsupported source format.")
        raw = self.read(name)
        try:
            text = raw.decode("utf-8")
        except UnicodeError:
            raise TaskError("encoding", "Only UTF-8 source is supported.", Status.PARTIAL) from None
        if "\x00" in text or SECRET.search(text):
            raise denied("File is binary or contains potential credentials.")
        return raw, text

    def walk(self, storage=False):
        queue = [self.root]
        seen = 0
        while queue:
            folder = queue.pop()
            self.budget.check()
            try:
                check_chain(folder)
                with os.scandir(folder) as entries:
                    for item in entries:
                        self.budget.check()
                        seen += 1
                        if seen > MAX_ENTRIES:
                            self.limits.append("Directory entry limit reached; inventory is partial.")
                            return
                        name = item.name
                        if private(name) or (
                            name.startswith(".") and not (storage and name.lower() in CACHE)
                        ):
                            continue
                        if not storage and name.lower() in BACKUP | CACHE:
                            continue
                        info = Path(item.path).lstat()
                        if linked(info):
                            continue
                        path = Path(item.path)
                        rel = path.relative_to(self.root).as_posix()
                        try:
                            parts(rel)
                        except TaskError:
                            continue
                        if stat.S_ISDIR(info.st_mode):
                            queue.append(path)
                        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                            yield rel, info.st_size
            except OSError:
                self.limits.append("A directory or file was inaccessible during discovery.")
