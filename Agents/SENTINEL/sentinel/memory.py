"""Opt-in scoped ledger of finding states, revisions and evidence digests."""

import json
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .policy import AGENTS
from .schemas import valid_id

STATES = {"OPEN", "VERIFICATION_PENDING", "REMEDIATED", "REOPENED"}


@dataclass(frozen=True)
class MemoryScope:
    project: str
    agent: str
    task: str
    permissions: frozenset[str]


class ScopedMemory:
    def __init__(self, database, scope):
        if (
            not isinstance(scope, MemoryScope)
            or scope.agent not in AGENTS
            or not all(valid_id(x) for x in (scope.task, scope.project))
        ):
            raise ValueError("A trusted project, agent and task are required.")
        self.path, self.scope = Path(database), scope

    def _db(self, permission):
        if permission not in self.scope.permissions:
            raise PermissionError("Memory operation denied.")
        db = sqlite3.connect(self.path, timeout=2)
        db.execute("PRAGMA secure_delete=ON")
        db.execute("""CREATE TABLE IF NOT EXISTS assessments
            (project TEXT,agent TEXT,task TEXT,id TEXT,revision INTEGER,expires INTEGER,payload TEXT,
             PRIMARY KEY(project,agent,task,id))""")
        # Expire records on every access, including review.
        db.execute(
            "DELETE FROM assessments WHERE project=? AND agent=? AND task=? AND expires<=?",
            (self.scope.project, self.scope.agent, self.scope.task, int(time.time())),
        )
        db.commit()
        return db

    def _key(self, record):
        if not isinstance(record, str) or not re.fullmatch("[0-9a-f]{20}", record):
            raise ValueError("Use a generated finding ID.")
        return self.scope.project, self.scope.agent, self.scope.task, record

    def save(self, record, state, release_sha256, evidence_sha256, days, *, expected_revision=0):
        key = self._key(record)
        if state not in STATES or not all(
            re.fullmatch("[a-f0-9]{64}", x) for x in (release_sha256, evidence_sha256)
        ):
            raise ValueError("Expected known status and provenance hashes.")
        if (
            type(days) is not int
            or not 1 <= days <= 90
            or type(expected_revision) is not int
            or expected_revision < 0
        ):
            raise ValueError("Invalid retention or revision.")
        payload = json.dumps(dict(state=state, release=release_sha256, evidence=evidence_sha256))
        rev = expected_revision + 1
        with closing(self._db("memory_write")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT revision FROM assessments WHERE project=? AND agent=? AND task=? AND id=?", key
            ).fetchone()
            if (row[0] if row else 0) != expected_revision:
                raise ValueError("Record revision changed.")
            db.execute(
                "INSERT OR REPLACE INTO assessments VALUES(?,?,?,?,?,?,?)",
                (*key, rev, int(time.time()) + 86400 * days, payload),
            )
        return rev

    def export(self):
        with closing(self._db("memory_read")) as db:
            rows = db.execute(
                "SELECT id,revision,expires,payload FROM assessments WHERE project=? AND agent=? AND task=? ORDER BY id",
                (self.scope.project, self.scope.agent, self.scope.task),
            )
            return [dict(id=k, revision=r, expires=e, **json.loads(v)) for k, r, e, v in rows]

    def delete(self, record):
        key = self._key(record)
        with closing(self._db("memory_delete")) as db, db:
            return (
                db.execute(
                    "DELETE FROM assessments WHERE project=? AND agent=? AND task=? AND id=?", key
                ).rowcount
                == 1
            )
