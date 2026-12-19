"""
core/knowledge/store.py — the document index: one SQLite file with an FTS5 (BM25) table and optional meaning vectors.

Location: memory/knowledge.db next to JARVIS's other memory files ("JARVIS_KNOWLEDGE_DB" overrides it, for tests).
Schema and BM25 + vector Reciprocal Rank Fusion adapted from OpenJarvis (https://github.com/open-jarvis/OpenJarvis),
src/openjarvis/connectors/store.py and hybrid_search.py, Apache License 2.0 (see THIRD_PARTY_NOTICES.md).
Changes for JARVIS: local files only (no connectors, threads or participants), per-folder roots, brute-force cosine in
numpy (fine for a personal library of tens of thousands of passages).
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from core.knowledge.embedder import from_blob

RRF_K = 60

_SCHEMA = """
CREATE TABLE IF NOT EXISTS roots (path TEXT PRIMARY KEY, added REAL);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, root TEXT NOT NULL, mtime REAL, size INTEGER, indexed REAL);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    idx INTEGER, heading TEXT, text TEXT, vec BLOB, vec_model TEXT);
CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, heading, content='chunks', content_rowid='id',
                                                        tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
  INSERT INTO chunks_fts(rowid, text, heading) VALUES (new.id, new.text, new.heading); END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
  INSERT INTO chunks_fts(chunks_fts, rowid, text, heading) VALUES ('delete', old.id, old.text, old.heading); END;
"""


@dataclass
class Hit:
    path: str
    heading: str
    text: str
    score: float
    bm25_rank: int | None
    vector_rank: int | None


def default_path() -> Path:
    env = os.environ.get("JARVIS_KNOWLEDGE_DB")
    if env:
        return Path(env)
    from memory.config_manager import get_base_dir
    return get_base_dir() / "memory" / "knowledge.db"


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or default_path())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(_SCHEMA)

    # ── writing ─────────────────────────────────────────────────────────────
    def add_root(self, root: str) -> None:
        import time
        with self._lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO roots(path, added) VALUES (?, ?)", (root, time.time()))

    def roots(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT path FROM roots ORDER BY path")]

    def stamp(self, path: str) -> tuple[float, int] | None:
        row = self.db.execute("SELECT mtime, size FROM documents WHERE path = ?", (path,)).fetchone()
        return (row[0], row[1]) if row else None

    def put(self, path: str, root: str, mtime: float, size: int, passages, vecs=None, model: str = "") -> int:
        import time
        with self._lock, self.db:
            self.db.execute("DELETE FROM documents WHERE path = ?", (path,))
            cur = self.db.execute("INSERT INTO documents(path, root, mtime, size, indexed) VALUES (?, ?, ?, ?, ?)",
                                  (path, root, mtime, size, time.time()))
            doc_id = cur.lastrowid
            for i, p in enumerate(passages):
                blob = vecs[i].astype(np.float32).tobytes() if vecs is not None else None
                self.db.execute("INSERT INTO chunks(doc_id, idx, heading, text, vec, vec_model) VALUES (?, ?, ?, ?, ?, ?)",
                                (doc_id, p.index, p.heading, p.text, blob, model if blob else None))
            return doc_id

    def drop_missing(self, root: str, seen: set[str]) -> int:
        with self._lock, self.db:
            gone = [r[0] for r in self.db.execute("SELECT path FROM documents WHERE root = ?", (root,)) if r[0] not in seen]
            for p in gone:
                self.db.execute("DELETE FROM documents WHERE path = ?", (p,))
            return len(gone)

    def forget(self, root: str) -> int:
        with self._lock, self.db:
            n = self.db.execute("SELECT COUNT(*) FROM documents WHERE root = ? OR path = ?", (root, root)).fetchone()[0]
            self.db.execute("DELETE FROM documents WHERE root = ? OR path = ?", (root, root))
            self.db.execute("DELETE FROM roots WHERE path = ?", (root,))
            return n

    # ── reading ─────────────────────────────────────────────────────────────
    def counts(self) -> dict:
        docs = self.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        chunks = self.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        vecs = self.db.execute("SELECT COUNT(*) FROM chunks WHERE vec IS NOT NULL").fetchone()[0]
        per_root = dict(self.db.execute("SELECT root, COUNT(*) FROM documents GROUP BY root").fetchall())
        return {"documents": docs, "passages": chunks, "with_meaning": vecs, "folders": per_root}

    def _bm25(self, query: str, limit: int, root: str | None) -> list[int]:
        terms = [t for t in re.findall(r"\w+", query.lower()) if len(t) > 1]
        if not terms:
            return []
        match = " OR ".join(f'"{t}"' for t in terms)
        sql = ("SELECT c.id FROM chunks_fts f JOIN chunks c ON c.id = f.rowid JOIN documents d ON d.id = c.doc_id "
               "WHERE chunks_fts MATCH ?" + (" AND (d.root = ? OR d.path LIKE ?)" if root else "") +
               " ORDER BY bm25(chunks_fts, 1.0, 2.0) LIMIT ?")
        args = [match] + ([root, root.rstrip("/\\") + "%"] if root else []) + [limit]
        try:
            return [r[0] for r in self.db.execute(sql, args)]
        except sqlite3.OperationalError:
            return []

    def _vector(self, qvec: np.ndarray, model: str, limit: int, root: str | None) -> list[int]:
        sql = "SELECT c.id, c.vec FROM chunks c JOIN documents d ON d.id = c.doc_id WHERE c.vec IS NOT NULL AND c.vec_model = ?"
        args: list = [model]
        if root:
            sql += " AND (d.root = ? OR d.path LIKE ?)"
            args += [root, root.rstrip("/\\") + "%"]
        rows = self.db.execute(sql, args).fetchall()
        if not rows:
            return []
        ids = [r[0] for r in rows]
        mat = np.stack([from_blob(r[1]) for r in rows])
        sims = mat @ qvec.astype(np.float32)
        order = np.argsort(-sims)[:limit]
        return [ids[i] for i in order]

    def search(self, query: str, k: int = 5, qvec: np.ndarray | None = None, model: str = "",
               root: str | None = None) -> list[Hit]:
        pool = max(k * 6, 30)
        bm = self._bm25(query, pool, root)
        vec = self._vector(qvec, model, pool, root) if qvec is not None and model else []
        scores: dict[int, float] = {}
        for rank, cid in enumerate(bm):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
        for rank, cid in enumerate(vec):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (RRF_K + rank + 1)
        best = sorted(scores, key=lambda c: -scores[c])[:k]
        hits = []
        for cid in best:
            row = self.db.execute("SELECT d.path, c.heading, c.text FROM chunks c JOIN documents d ON d.id = c.doc_id "
                                  "WHERE c.id = ?", (cid,)).fetchone()
            if row:
                hits.append(Hit(row[0], row[1] or "", row[2], scores[cid], bm.index(cid) + 1 if cid in bm else None,
                                vec.index(cid) + 1 if cid in vec else None))
        return hits

    def close(self) -> None:
        self.db.close()
