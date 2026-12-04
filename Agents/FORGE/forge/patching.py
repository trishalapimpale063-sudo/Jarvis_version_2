"""One reviewed edit per transaction. Checkpoints are held in a host-owned directory."""

import ast
import difflib
import json
import os
import re
import shutil
import tempfile
import uuid
from pathlib import Path

from .gitinfo import git_diff
from .schemas import Status, TaskError
from .workspace import EDITABLE, MAX_FILE, SECRET, check_chain, denied, digest


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def state_root(root, ws):
    if not root:
        raise denied("Select a host-owned checkpoint directory outside the target project.")
    state = Path(root).absolute()
    if state == ws.root or state.is_relative_to(ws.root):
        raise denied("Keep the host-owned state directory outside the target workspace.")
    # Only the host can select this location. Refuse reparse points in every ancestor.
    for parent in (*reversed(state.parents), state):
        if parent.exists() or parent.is_symlink():
            check_chain(parent)
        else:
            parent.mkdir(mode=0o700)
    return state


def proposal(ws, edit):
    if not isinstance(edit, dict):
        raise ValueError("Expected an edit object.")
    path, old, new = (edit[k] for k in ("path", "old", "new"))
    if (
        not all(isinstance(s, str) for s in (path, old, new))
        or not old
        or old == new
        or max(len(old), len(new)) > 16000
    ):
        raise ValueError("Supply one distinct, bounded edit.")
    raw, text = ws.source(path)
    if Path(path).suffix.lower() not in EDITABLE or SECRET.search(new) or "\0" in new:
        raise denied("Edit has a protected file type or content.")
    # Convert UI line endings to the file's prevailing convention when possible.
    if "\r\n" in text and "\n" not in text.replace("\r\n", ""):
        old = old.replace("\r\n", "\n").replace("\n", "\r\n")
        new = new.replace("\r\n", "\n").replace("\n", "\r\n")
    if text.count(old) != 1:
        raise TaskError(
            "anchor_conflict", "Edit anchor must occur exactly once in the current file.", Status.BLOCKED
        )
    after = text.replace(old, new, 1)
    if len(after.encode()) > MAX_FILE or not after.strip():
        raise denied("Patch exceeds file-size limits or empties the file.")
    if path.endswith(".py"):
        ast.parse(after)
    core = {
        "workspace": str(ws.root),
        "path": path,
        "before": digest(raw),
        "after": digest(after.encode()),
    }
    diff = "".join(
        difflib.unified_diff(text.splitlines(True), after.splitlines(True), "a/" + path, "b/" + path)
    )
    if len(diff) > 32000:
        raise ValueError("Diff too large for a single review.")
    return {
        "id": digest(canonical(core)),
        **core,
        "edit": {"path": path, "old": old, "new": new},
        "diff": diff,
        "git": git_diff(ws, path, text),
    }


def switch(ws, name, before, after, checkpoint):
    """A concurrent replacement wins. Keep displaced bytes if restoring would overwrite it."""
    path = ws.path(name)
    if digest(ws.read(name)) != before:
        raise TaskError("stale_edit", "File changed after review. Request a fresh diff.", Status.BLOCKED)
    # Keep original and replacement on the same volume. Exclusive hard-link publication
    # never overwrites a new path created by a concurrent editor.
    stage = Path(tempfile.mkdtemp(prefix=".forge-stage-", dir=path.parent))
    original, ready = stage / "original", stage / "ready"
    try:
        ready.write_bytes(after)
        shutil.copystat(path, ready, follow_symlinks=False)
        probe = stage / "link-probe"
        os.link(ready, probe)
        probe.unlink()
        ws.budget.check()
        os.replace(path, original)
        try:
            with original.open("rb") as f:
                if digest(f.read(MAX_FILE + 1)) != before:
                    raise TaskError(
                        "stale_edit", "Concurrent edit detected during publication.", Status.BLOCKED
                    )
            os.link(ready, path)
        except BaseException:
            try:
                os.link(original, path)
                original.unlink()
            except FileExistsError:
                raise TaskError(
                    "concurrent_edit",
                    f"A concurrent file was preserved. Displaced original remains at {original}; checkpoint {checkpoint}.",
                    Status.BLOCKED,
                ) from None
            raise
        original.unlink()
    finally:
        if ready.exists():
            ready.unlink()
        # A displaced original is deliberately retained on a collision or IO failure.
        if not original.exists():
            stage.rmdir()

    # Finish this bounded integrity check even if cancellation was requested mid-commit.
    from .workspace import Workspace

    if digest(Workspace(ws.root).read(name)) != digest(after):
        raise TaskError(
            "concurrent_edit",
            f"Published bytes changed during verification. Review checkpoint {checkpoint}.",
            Status.BLOCKED,
        )


def apply(ws, edit, approval, state):
    p = proposal(ws, edit)
    if p["id"] != approval:
        raise denied("Host approval must match the exact reviewed patch and workspace.")
    folder = state_root(state, ws) / uuid.uuid4().hex
    folder.mkdir(mode=0o700)
    raw = ws.read(p["path"])
    if digest(raw) != p["before"]:
        raise TaskError(
            "stale_edit", "The source changed while recording the checkpoint.", Status.BLOCKED
        )
    af = raw.decode().replace(p["edit"]["old"], p["edit"]["new"], 1).encode()
    (folder / "original").write_bytes(raw)
    meta = {k: p[k] for k in ("workspace", "path", "before", "after", "id")}
    (folder / "record.json").write_bytes(canonical(meta))
    switch(ws, p["path"], p["before"], af, folder.name)
    return {"checkpoint": folder.name, **meta, "diff": p["diff"]}


def rollback(ws, checkpoint, approval, state):
    if (
        not isinstance(checkpoint, str)
        or not re.fullmatch("[a-f0-9]{32}", checkpoint)
        or approval != checkpoint
    ):
        raise denied("Host approval must match the checkpoint ID.")
    folder = state_root(state, ws) / checkpoint
    check_chain(folder / "record.json")
    check_chain(folder / "original")
    m = json.loads((folder / "record.json").read_bytes())
    raw = (folder / "original").read_bytes()
    if m["workspace"] != str(ws.root) or digest(raw) != m["before"]:
        raise denied("Checkpoint workspace or digest does not match.")
    switch(ws, m["path"], m["after"], raw, checkpoint)
    return {"checkpoint": checkpoint, "path": m["path"], "restored_sha256": digest(raw)}
