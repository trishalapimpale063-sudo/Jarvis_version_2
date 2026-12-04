"""One host-owned database per learner. Nothing opens it implicitly."""

from contextlib import closing, contextmanager
import json
import sqlite3
from datetime import timedelta
from .schemas import valid_id


class ScopedMemory:
    def __init__(self, path, retention_days=90):
        if not 1 <= retention_days <= 365:
            raise ValueError("Choose 1 to 365 days of retention.")
        self.path = path
        self.retention_days = retention_days
        with self.connect() as c:
            c.execute(
                "create table if not exists records(scope text,id text,kind text,payload text,provenance text,expires text,primary key(scope,id))"
            )

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            yield db

    def put(self, scope, ident, kind, payload, provenance, today):
        if (
            not valid_id(scope)
            or not valid_id(ident)
            or kind not in ("preference", "assessment", "review", "goal", "formula")
        ):
            raise ValueError("Invalid educational record.")
        raw = json.dumps(payload, allow_nan=False)
        if len(raw) > 4000:
            raise ValueError("Profile record is too large.")
        with self.connect() as c:
            c.execute("delete from records where expires<=?", (today.isoformat(),))
            c.execute(
                "insert or replace into records values(?,?,?,?,?,?)",
                (
                    scope,
                    ident,
                    kind,
                    raw,
                    provenance,
                    (today + timedelta(days=self.retention_days)).isoformat(),
                ),
            )

    def export(self, scope, today):
        with self.connect() as c:
            c.execute("delete from records where expires<=?", (today.isoformat(),))
            return [
                dict(id=i, kind=k, data=json.loads(v), provenance=p, expires=e)
                for i, k, v, p, e in c.execute(
                    "select id,kind,payload,provenance,expires from records where scope=? order by rowid",
                    (scope,),
                )
            ]

    def delete(self, scope, ident):
        with self.connect() as c:
            return c.execute("delete from records where scope=? and id=?", (scope, ident)).rowcount
