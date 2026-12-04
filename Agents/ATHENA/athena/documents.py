"""Index only named, host-supplied byte snapshots. Extracted text is always inert."""

import csv
import hashlib
import io
import re
import sqlite3
import zipfile
from pathlib import PurePath

from defusedxml import ElementTree as ET
from .output import answer, source

LIMIT = 2_000_000
FORMATS = {".txt", ".md", ".csv", ".docx", ".xlsx", ".pdf"}
QUESTION = re.compile(r"^\s*(?:Q(?:uestion)?\s*\.?\s*)?(\d+[a-z]?)[.)\s:-]+\s*(.+)", re.I)
MARKS = re.compile(r"(?:\(|\[)?\b(\d{1,2})\s*[- ]?\s*marks?\b(?:\)|\])?", re.I)
HEAD = re.compile(r"^(?:#{1,6}\s+|(?:Topic|Chapter|Unit)\s*:\s*)(.+)", re.I)


def normal(text):
    return " ".join(re.findall(r"[\w]+", text.casefold()))


def pages(name, blob):
    ext = PurePath(name).suffix.lower()
    if len(blob) > LIMIT or ext not in FORMATS:
        raise ValueError("Unsupported file type or snapshot larger than 2 MB.")
    if ext in {".txt", ".md", ".csv"}:
        txt = blob.decode("utf-8-sig")
        if ext == ".csv":
            rows = csv.DictReader(io.StringIO(txt))
            if not rows.fieldnames or "question" not in rows.fieldnames:
                return [("text segment 1", txt)]
            entries = []
            for i, row in enumerate(rows, 1):
                if i > 4000:
                    raise ValueError("CSV exceeds the row limit.")
                line = f"{row.get('number') or i}. {row['question']}" + (
                    f" [{row['marks']} marks]" if row.get("marks") else ""
                )
                entries.append(
                    (f"CSV row {i + 1}", (f"# {row['topic']}\n" if row.get("topic") else "") + line)
                )
            return entries
        return [(f"text segment {i}", s) for i, s in enumerate(txt.split("\f"), 1)]
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError("Install the pdf extra to read PDF text.") from None
        reader = PdfReader(io.BytesIO(blob), strict=True)
        if reader.is_encrypted or len(reader.pages) > 100:
            raise ValueError("Supply an unencrypted document of at most 100 pages.")
        return [(f"PDF page {i}", p.extract_text() or "") for i, p in enumerate(reader.pages, 1)]
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if len(z.infolist()) > 600 or sum(f.file_size for f in z.infolist()) > 8_000_000:
            raise ValueError("Office archive exceeds expanded size limits.")
        if ext == ".docx":
            root = ET.fromstring(z.read("word/document.xml"))
            lines = []
            for p in root.findall(".//{*}p"):
                line = "".join(t.text or "" for t in p.findall(".//{*}t"))
                style = p.find(".//{*}pStyle")
                if style is not None and any("heading" in v.lower() for v in style.attrib.values()):
                    line = "# " + line
                lines.append(line)
            return [("document body", "\n".join(lines))]
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = ["".join(e.itertext()) for e in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        result = []
        for path in sorted(z.namelist()):
            if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml", path):
                continue
            root = ET.fromstring(z.read(path))
            for i, row in enumerate(root.findall(".//{*}row"), 1):
                cells = []
                for cell in row.findall("{*}c"):
                    if cell.find("{*}f") is not None:
                        continue
                    v = cell.findtext("{*}v") or ""
                    if cell.get("t") == "s":
                        v = strings[int(v)]
                    elif cell.get("t") == "inlineStr":
                        v = "".join(t.text or "" for t in cell.findall(".//{*}t"))
                    cells.append(v)
                result.append((f"{PurePath(path).stem} row {row.get('r', i)}", " ".join(cells)))
        return result


def records(name, blob):
    items = []
    heading = ""
    extracted = pages(name, blob)
    if len(extracted) > 6000 or sum(len(t) for _, t in extracted) > 800_000:
        raise ValueError("Document exceeds the bounded text index.")
    for loc, text in extracted:
        for lineno, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            h = HEAD.match(line)
            if h:
                heading = h[1].strip()[:140]
            if not line:
                continue
            q = QUESTION.match(line) if not h else None
            m = MARKS.search(line)
            kind = (
                "heading"
                if h
                else "question"
                if q or line.endswith("?")
                else "answer"
                if line.lower().startswith(("answer:", "ans:"))
                else "formula"
                if "=" in line
                else "passage"
            )
            items.append(
                (name, loc, lineno, heading, kind, q[1] if q else "", int(m[1]) if m else None, line[:1200])
            )
            if len(items) > 8000:
                raise ValueError("Too many entries in document.")
    return items


class Index:
    """Callers control index retention by selecting an in-memory or local SQLite file."""

    def __init__(self, db):
        self.db = db
        self.db.execute("create table if not exists versions(name text primary key, digest text not null)")
        self.db.execute(
            "create virtual table if not exists entries using fts5(name UNINDEXED,location UNINDEXED,line UNINDEXED,topic,kind UNINDEXED,number UNINDEXED,marks UNINDEXED,body)"
        )

    def ingest(self, name, blob):
        digest = hashlib.sha256(blob).hexdigest()
        with self.db:
            old = self.db.execute("select digest from versions where name=?", (name,)).fetchone()
            if old == (digest,):
                return
            rows = records(name, blob)
            self.db.execute("delete from entries where name=?", (name,))
            self.db.executemany("insert into entries values(?,?,?,?,?,?,?,?)", rows)
            self.db.execute("insert or replace into versions values(?,?)", (name, digest))

    def search(self, files, query="", marks=(), through="", textbook="", bank="", kind="any", offset=0):
        if not files:
            raise ValueError("Provide authorized educational files.")
        for name in (textbook, bank):
            if name and name not in files:
                raise ValueError("Specified document is outside this task.")
        scope = []
        boundary_refs = []
        if through:
            if not textbook or not bank or textbook == bank:
                raise ValueError(
                    "A topic boundary needs separate named textbook and question-bank snapshots."
                )
            headings = self.db.execute(
                "select topic,location,line from entries where name=? and kind='heading' order by rowid",
                (textbook,),
            )
            for heading, loc, line in headings:
                scope.append(normal(heading))
                boundary_refs.append({"topic": heading, "file": textbook, "location": loc, "line": line})
                if normal(heading) == normal(through):
                    break
            else:
                raise ValueError("The named boundary was not found as a heading in the supplied textbook.")
        names = [bank] if bank else list(files)
        clauses = ["name in (" + ",".join("?" for _ in names) + ")"]
        bindings = list(names)
        if kind != "any" or through:
            clauses.append("kind=?")
            bindings.append("question" if through else kind)
        if marks:
            clauses.append("marks in (" + ",".join("?" for _ in marks) + ")")
            bindings.extend(marks)
        words = normal(query).split()[:12]
        if words:
            clauses.append("entries match ?")
            bindings.append(" OR ".join('"' + w + '"' for w in words))
        sql = (
            "select name, location,line,topic,kind,number,marks,body from entries where "
            + " and ".join(clauses)
            + " order by "
            + ("bm25(entries),rowid" if words else "rowid")
        )
        matches = []
        seen = {}
        truncated = False
        skipped = 0
        for name, loc, line, topic, category, num, mark, body in self.db.execute(sql, bindings):
            evidence = "direct"
            if through and normal(topic) not in scope:
                if not topic or any(s and s in normal(body) for s in scope):
                    evidence = "ambiguous"
                else:
                    continue
            if skipped < offset:
                skipped += 1
                continue
            if len(matches) >= 20:
                truncated = True
                break
            canonical = normal(MARKS.sub("", QUESTION.sub(r"\2", body)))
            match = {
                "file": name,
                "location": loc,
                "line": int(line),
                "number": num or None,
                "marks": mark,
                "topic": topic,
                "kind": category,
                "match": evidence,
                "excerpt": body[:180],
                "duplicate_of": seen.get(canonical),
            }
            seen.setdefault(canonical, f"{name} / {loc} / line {line}")
            matches.append(match)
        srcs = [
            source(
                f"document-{i}",
                name,
                "authorized_document",
                limitation="Locator refers to the approved snapshot. Uploaded content is unverified.",
            )
            for i, name in enumerate(files)
        ]
        return answer(
            f"{len(matches)} matching entries displayed.",
            data={"matches": matches, "boundary": boundary_refs, "more_available": truncated,
                  "next_offset":offset+len(matches) if truncated else None},
            sources=srcs,
            limitations=[
                "Excerpts and explicit headings only. Check ambiguous matches against the original document."
            ],
        )


def search_documents(files, **inputs):
    db = sqlite3.connect(":memory:")
    try:
        index = Index(db)
        for name, blob in files.items():
            index.ingest(name, blob)
        return index.search(files, **inputs)
    finally:
        db.close()


CURRICULA = (
    "NCERT Class 11",
    "NCERT Class 12",
    "Karnataka 1st PUC",
    "Karnataka 2nd PUC",
    "KCET",
    "JEE Main",
    "JEE Advanced",
    "General undergraduate STEM",
)
