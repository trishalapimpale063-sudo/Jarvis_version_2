"""User-approved scoped technical notes in a host-owned SQLite database."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .schemas import valid_id
from .workspace import SECRET


class ScopedMemory:
    def __init__(self, database):
        self.path = Path(database)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS notes(scope TEXT, id TEXT, version INTEGER, kind TEXT, summary TEXT, revision TEXT, updated TEXT, PRIMARY KEY(scope,id))"
            )

    def save(self, scope, key, kind, summary, revision, *, approved=False):
        if (
            approved is not True
            or not valid_id(scope)
            or not valid_id(key)
            or kind
            not in {"architecture", "convention", "diagnosis", "pattern", "decision", "reference"}
            or not isinstance(summary, str)
            or not 0 < len(summary) <= 500
            or "\n" in summary
            or SECRET.search(summary)
            or not isinstance(revision, str)
            or len(revision) != 64
            or any(c not in "0123456789abcdef" for c in revision)
        ):
            raise ValueError(
                "Approval, scoped IDs, a short nonsecret technical note and a repository digest are required."
            )
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO notes VALUES(?,?,1,?,?,?,?) ON CONFLICT(scope,id) DO UPDATE SET version=version+1, kind=excluded.kind, summary=excluded.summary, revision=excluded.revision, updated=excluded.updated",
                (scope, key, kind, summary, revision, datetime.now(timezone.utc).isoformat()),
            )

    def review(self, scope, current_revision):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return [
                dict(row, stale=row["revision"] != current_revision)
                for row in db.execute("SELECT * FROM notes WHERE scope=? ORDER BY id", (scope,))
            ]

    def export(self, scope, current_revision):
        return json.dumps(self.review(scope, current_revision), ensure_ascii=False, indent=2)

    def delete(self, scope, key, *, approved=False):
        if approved is not True:
            raise PermissionError("Deletion requires approval.")
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute("DELETE FROM notes WHERE scope=? AND id=?", (scope, key)).rowcount == 1
