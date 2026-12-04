"""Inspect ordinary loose Git objects without executing repository hooks or commands."""

import difflib
import hashlib
import re
import stat
import zlib

from .workspace import SECRET, check_chain, parts


def git_diff(ws, name, current):
    git = ws.root / ".git"
    if not git.exists():
        return {"status": "unversioned", "detail": "No Git metadata at this workspace root."}

    def read(rel, limit):
        path = git.joinpath(*parts(rel))
        check_chain(path)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            raise ValueError
        with path.open("rb") as f:
            data = f.read(limit + 1)
        if len(data) > limit:
            raise ValueError
        return data

    def obj(oid, kind):
        if not re.fullmatch("[a-f0-9]{40}", oid):
            raise ValueError
        packed = read("objects/" + oid[:2] + "/" + oid[2:], 1024 * 1024)
        dec = zlib.decompressobj()
        raw = dec.decompress(packed, 1024 * 1024)
        if not dec.eof or hashlib.sha1(raw).hexdigest() != oid:
            raise ValueError
        header, body = raw.split(b"\0", 1)
        if header != kind + b" " + str(len(body)).encode():
            raise ValueError
        return body

    try:
        head = read("HEAD", 1024).decode("ascii").strip()
        if head.startswith("ref: refs/"):
            head = read(head[5:], 128).decode("ascii").strip()
        commit = obj(head, b"commit")
        oid = commit.splitlines()[0].decode().removeprefix("tree ")
        for piece in parts(name):
            tree = obj(oid, b"tree")
            children = {}
            while tree:
                label, tail = tree.split(b"\0", 1)
                children[label.split(b" ", 1)[1]] = tail[:20].hex()
                tree = tail[20:]
            if piece.encode() not in children:
                return {"status": "absent_from_HEAD", "path": name}
            oid = children[piece.encode()]
        base = obj(oid, b"blob").decode("utf8")
        if SECRET.search(base):
            raise ValueError
        diff = list(
            difflib.unified_diff(
                base.splitlines(), current.splitlines(), "HEAD/" + name, name, lineterm=""
            )
        )
        return {
            "status": "modified" if base != current else "clean",
            "head": head,
            "diff": "\n".join(diff)[:8000],
        }
    except (OSError, UnicodeError, ValueError, IndexError, zlib.error):
        return {
            "status": "unavailable",
            "detail": "Packed history, worktrees, protected content or unsupported Git layout. Current workspace bytes remain authoritative.",
        }
