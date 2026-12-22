"""
core/knowledge — JARVIS reads your notes, documents and code folders, and answers from them with the file named.

    index(path)    add a folder (or one file) to the index; only new or changed files are read again
    search(query)  the passages that best match, by words (BM25) and, with a local embedding model, by meaning
    status()       what is indexed;  forget(path)  remove a folder from the index (your files are untouched)

Protected files (core/safety/file_policy.py) are never read: keys, tokens, .env files, browser profiles and the like are
skipped even inside an indexed folder. Hidden folders, .git, node_modules and virtual environments are skipped too.

Ported from OpenJarvis's knowledge store and hybrid search (https://github.com/open-jarvis/OpenJarvis, Apache License
2.0; see THIRD_PARTY_NOTICES.md).
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path

from core.knowledge import chunker, embedder, extract
from core.knowledge.store import Hit, Store

SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env", ".tox", ".idea", ".vscode",
             "dist", "build", ".cache", "site-packages", "$recycle.bin", "system volume information"}
MAX_FILES = 5000

_store: Store | None = None
_lock = threading.Lock()


def store() -> Store:
    global _store
    with _lock:
        if _store is None or not _store.path.exists():
            _store = Store()
        return _store


def reset() -> None:
    global _store
    with _lock:
        if _store is not None:
            _store.close()
        _store = None


@dataclass
class IndexReport:
    root: str
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    skipped_protected: int = 0
    skipped: dict = field(default_factory=dict)        # reason -> count
    passages: int = 0
    meaning: str = ""                                  # embedding model used, "" = words only
    stopped_at_limit: bool = False

    def summary(self) -> str:
        bits = [f"Indexed {self.root}: {self.added} new, {self.updated} changed, {self.unchanged} unchanged"]
        if self.removed:
            bits.append(f"{self.removed} removed")
        bits.append(f"{self.passages} passages written")
        if self.skipped_protected:
            bits.append(f"{self.skipped_protected} protected files skipped")
        for why, n in sorted(self.skipped.items(), key=lambda x: -x[1])[:3]:
            bits.append(f"{n} skipped ({why})")
        bits.append(f"search by meaning with {self.meaning}" if self.meaning else
                    "search by words only (install a local embedding model such as 'ollama pull nomic-embed-text' "
                    "for search by meaning)")
        if self.stopped_at_limit:
            bits.append(f"stopped after {MAX_FILES} files; index sub-folders separately")
        return ". ".join(bits) + "."


def _files(root: Path):
    if root.is_file():
        yield root
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d.lower() not in SKIP_DIRS]
        for f in filenames:
            yield Path(dirpath) / f


def index(path: str, progress=None) -> IndexReport:
    from core.safety import file_policy
    root = Path(os.path.expandvars(os.path.expanduser(path))).resolve()
    if not root.exists():
        raise FileNotFoundError(f"{path} does not exist")
    why = file_policy.sensitive_reason(str(root))
    if why:
        raise PermissionError(f"{path} is protected: {why}")
    st, rep = store(), IndexReport(root=str(root))
    emb = embedder.find()
    rep.meaning = emb.name if emb else ""
    st.add_root(str(root))
    seen: set[str] = set()
    for n, f in enumerate(_files(root)):
        if n >= MAX_FILES:
            rep.stopped_at_limit = True
            break
        if file_policy.is_sensitive(str(f)):           # checked first, so the report counts every protected file
            rep.skipped_protected += 1
            continue
        if f.suffix.lower() not in extract.SUPPORTED:
            continue
        key = str(f)
        seen.add(key)
        try:
            stat = f.stat()
        except OSError:
            continue
        old = st.stamp(key)
        if old and abs(old[0] - stat.st_mtime) < 1e-6 and old[1] == stat.st_size:
            rep.unchanged += 1
            continue
        try:
            text = extract.text_of(f)
        except extract.Unsupported as e:
            rep.skipped[str(e)] = rep.skipped.get(str(e), 0) + 1
            continue
        except Exception as e:
            rep.skipped[type(e).__name__] = rep.skipped.get(type(e).__name__, 0) + 1
            continue
        passages = [p for p in chunker.chunk(text) if p.text.strip()]
        if not passages:
            continue
        vecs = None
        if emb is not None:
            try:
                vecs = emb.embed([(p.heading + "\n" + p.text).strip() for p in passages])
            except Exception as e:
                print(f"[Knowledge] embedding failed for {f.name}: {type(e).__name__}: {e}")
                vecs = None
        st.put(key, str(root), stat.st_mtime, stat.st_size, passages, vecs, emb.name if emb and vecs is not None else "")
        rep.passages += len(passages)
        if old:
            rep.updated += 1
        else:
            rep.added += 1
        if progress:
            progress(f.name)
    if root.is_dir() and not rep.stopped_at_limit:
        rep.removed = st.drop_missing(str(root), seen)
    return rep


def search(query: str, k: int = 5, folder: str | None = None) -> list[Hit]:
    st = store()
    emb = embedder.find()
    qvec = None
    if emb is not None:
        try:
            qvec = emb.embed([query])[0]
        except Exception as e:
            print(f"[Knowledge] query embedding failed: {type(e).__name__}: {e}")
    root = str(Path(os.path.expanduser(folder)).resolve()) if folder else None
    return st.search(query, k=k, qvec=qvec, model=emb.name if emb else "", root=root)


def status() -> dict:
    st = store()
    return {**st.counts(), "roots": st.roots()}


def forget(path: str) -> int:
    return store().forget(str(Path(os.path.expanduser(path)).resolve()))
