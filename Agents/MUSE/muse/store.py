"""Project-scoped sqlite records, optimistic revisions and immutable content-addressed exports."""

import hashlib
import json
import os
import sqlite3
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from .schemas import valid_id


def project_id(value):
    if not valid_id(value) or not value.isascii():
        raise ValueError("Use a bounded project or record identifier.")
    return value


class Store:
    """The host selects a private, trusted directory. Request data never supplies filesystem paths."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "records.sqlite3"
        if self.db.is_symlink() or self.db.is_junction():
            raise ValueError("Database links are restricted.")
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS records (
                  project TEXT, kind TEXT, id TEXT, version INTEGER, body TEXT, source TEXT, expires REAL,
                  PRIMARY KEY(project,kind,id,version));
                CREATE TABLE IF NOT EXISTS assets (
                  project TEXT, digest TEXT, name TEXT, version INTEGER, metadata TEXT, created REAL,
                  PRIMARY KEY(project,name,version));
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.db, timeout=5)
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, project, kind, key, value, source, expected_version, days=30):
        project_id(project)
        project_id(key)
        if kind not in ("memory", "design") or type(days) is not int or not 1 <= days <= 365 or not source:
            raise ValueError("Provide a record kind, provenance and 1–365 day retention.")
        body = json.dumps(value, allow_nan=False, ensure_ascii=False)
        if len(body.encode()) > 200_000:
            raise ValueError("Record exceeds 200 KB.")
        now = time.time()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM records WHERE expires<=?", (now,))
            v = (
                db.execute(
                    "SELECT max(version) FROM records WHERE project=? AND kind=? AND id=?",
                    (project, kind, key),
                ).fetchone()[0]
                or 0
            )
            if expected_version != v:
                raise ValueError("Revision conflict. Read the current version.")
            size, count = db.execute(
                "SELECT sum(length(CAST(body AS BLOB))), count(*) FROM records WHERE project=? AND kind=? AND id=?",
                (project, kind, key),
            ).fetchone()
            if count >= 32 or (size or 0) + len(body.encode()) > 2_000_000:
                raise ValueError("This record reached its retained version or storage limit.")
            db.execute(
                "INSERT INTO records VALUES (?,?,?,?,?,?,?)",
                (project, kind, key, v + 1, body, source, now + days * 86400),
            )
        return {"id": key, "version": v + 1, "previous_version": v or None}

    def review(self, project, kind, key):
        with self.connection() as db:
            db.execute("DELETE FROM records WHERE expires<=?", (time.time(),))
            rows = db.execute(
                "SELECT version,body,source,expires FROM records WHERE project=? AND kind=? AND id=? ORDER BY version",
                (project_id(project), kind, project_id(key)),
            ).fetchall()
        return [{"version": v, "value": json.loads(b), "source": s, "expires": e} for v, b, s, e in rows]

    def delete(self, project, kind, key):
        with self.connection() as db:
            return db.execute(
                "DELETE FROM records WHERE project=? AND kind=? AND id=?",
                (project_id(project), kind, project_id(key)),
            ).rowcount

    def register(self, project, metadata, license, usage):
        project_id(project)
        name = metadata["name"]
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT max(version) FROM assets WHERE project=? AND name=?", (project, name)
            ).fetchone()
            prior = db.execute(
                "SELECT name FROM assets WHERE project=? AND digest=? LIMIT 1", (project, metadata["sha256"])
            ).fetchone()
            version = (row[0] or 0) + 1
            data = {
                **metadata,
                "duplicate_of": prior[0] if prior else None,
                "license": license,
                "authorized_usage": usage,
            }
            db.execute(
                "INSERT INTO assets VALUES (?,?,?,?,?,?)",
                (project, metadata["sha256"], name, version, json.dumps(data), time.time()),
            )
        return {"version": version, **data}

    def asset_history(self, project, name):
        with self.connection() as db:
            rows = db.execute(
                "SELECT version,metadata,created FROM assets WHERE project=? AND name=? ORDER BY version DESC LIMIT 64",
                (project_id(project), name),
            ).fetchall()
        return [
            {"version": v, "created": created, "project": project, **json.loads(meta)}
            for v, meta, created in reversed(rows)
        ]

    def artifact(self, project, extension, content):
        if extension not in ("json", "html", "css", "svg", "md", "png") or len(content) > 2_000_000:
            raise ValueError("Unsupported export format or size.")
        scope = hashlib.sha256(project_id(project).encode()).hexdigest()[:24]
        folder = self.root / scope
        if folder.is_symlink() or folder.is_junction():
            raise ValueError("Artifact directory links are restricted.")
        folder.mkdir(exist_ok=True)
        digest = hashlib.sha256(content).hexdigest()
        path = folder / f"{digest}.{extension}"
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            temp = Path(tmp.name)
            try:
                tmp.write(content)
            except BaseException:
                tmp.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            try:
                os.link(temp, path)
            except FileExistsError:
                if (
                    path.is_symlink()
                    or path.is_junction()
                    or path.stat().st_size != len(content)
                    or path.read_bytes() != content
                ):
                    raise ValueError("Artifact storage integrity check failed.")
        finally:
            temp.unlink(missing_ok=True)
        return {"ref": f"{scope}/{path.name}", "sha256": digest, "bytes": len(content), "format": extension}
