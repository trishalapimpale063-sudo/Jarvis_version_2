"""Host-managed, explicitly approved project memory in a scoped SQLite store."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from .privacy import sensitive
from .schemas import Status, TaskError, valid_id
from .tools.contracts import CCY, STR, arr, check_schema, enum, obj

KINDS = {
    "preference": obj({"summary_style": enum("brief", "detailed")}),
    "document": obj({"label": STR, "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}),
    "reference": obj({"name": STR, "url": STR, "date": STR}),
    "template": obj({"steps": arr(obj({"tool": STR, "inputs": {"type": "object"}}), 12)}),
    "project_context": obj(
        {"label": STR, "currency": CCY, "period": enum("day", "week", "month", "quarter", "year")}
    ),
}


class ScopedMemory:
    """A trusted host constructs one handle per project, never from wire parameters."""

    def __init__(self, database: Path, scope: str, *, max_entries=64, max_bytes=65536):
        if not valid_id(scope) or max_entries < 1 or max_bytes < 1:
            raise ValueError("Invalid scope or memory limit.")
        self.database, self.scope = Path(database), scope
        self.max_entries, self.max_bytes = max_entries, max_bytes
        with self.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS memory (
                scope TEXT, id TEXT, kind TEXT NOT NULL, payload TEXT NOT NULL, provenance TEXT NOT NULL,
                updated TEXT NOT NULL, size INTEGER NOT NULL, PRIMARY KEY (scope, id))""")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.database, timeout=3)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA secure_delete=ON")
            with db:
                yield db
        finally:
            db.close()

    def put(self, item_id, kind, payload, provenance, *, approved=False):
        if approved is not True:
            raise TaskError(
                "memory_approval",
                "An explicit host approval is required to store memory.",
                Status.BLOCKED,
            )
        if (
            not valid_id(item_id)
            or kind not in KINDS
            or not isinstance(provenance, str)
            or not 1 <= len(provenance.strip()) <= 240
        ):
            raise ValueError("Invalid memory ID, kind or provenance.")
        check_schema(payload, KINDS[kind])
        if sensitive([item_id, payload, provenance]):
            raise TaskError(
                "sensitive_memory", "Credential-shaped content is excluded from memory.", Status.BLOCKED
            )
        if kind == "reference":
            url = urlsplit(payload["url"])
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username
                or url.password
                or url.query
                or url.fragment
            ):
                raise ValueError(
                    "References require a public HTTPS URL without credentials, query or fragment."
                )
            date.fromisoformat(payload["date"])
        if kind == "template":
            from .tools.registry import REGISTRY

            for step in payload["steps"]:
                spec = REGISTRY.get(step["tool"])
                if spec is None:
                    raise ValueError("Unknown template tool.")
                check_schema(step["inputs"], spec.inputs)
        data = json.dumps(payload, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
        size = len((item_id + kind + data + provenance).encode("utf8"))
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            count, used = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(size),0) FROM memory WHERE scope=? AND id<>?",
                (self.scope, item_id),
            ).fetchone()
            if count + 1 > self.max_entries or used + size > self.max_bytes:
                raise TaskError(
                    "memory_limit", "The scoped memory limit would be exceeded.", Status.BLOCKED
                )
            db.execute(
                """INSERT INTO memory VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(scope,id) DO UPDATE SET kind=excluded.kind,payload=excluded.payload,
                provenance=excluded.provenance,updated=excluded.updated,size=excluded.size""",
                (self.scope, item_id, kind, data, provenance, datetime.now(UTC).isoformat(), size),
            )

    @staticmethod
    def unpack(row):
        if row is None:
            return None
        return {
            "id": row["id"],
            "kind": row["kind"],
            "payload": json.loads(row["payload"]),
            "provenance": row["provenance"],
            "updated": row["updated"],
        }

    def get(self, item_id):
        with self.connection() as db:
            return self.unpack(
                db.execute(
                    "SELECT * FROM memory WHERE scope=? AND id=?", (self.scope, item_id)
                ).fetchone()
            )

    def export(self):
        with self.connection() as db:
            return {
                "scope": self.scope,
                "records": [
                    self.unpack(r)
                    for r in db.execute("SELECT * FROM memory WHERE scope=? ORDER BY id", (self.scope,))
                ],
            }

    def delete(self, item_id):
        with self.connection() as db:
            return bool(
                db.execute("DELETE FROM memory WHERE scope=? AND id=?", (self.scope, item_id)).rowcount
            )
