"""Text-only extraction from bounded byte snapshots. No external resources are followed."""

import csv
import io
import json
import os
import re
import stat
import zipfile
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from xml.etree import ElementTree as ET
from xml.parsers import expat

from .records import Passage, Source
from .schemas import strict_json

MAX_BYTES = 3_000_000
MAX_TEXT = 400_000
FORMATS = {".pdf", ".txt", ".md", ".docx", ".csv", ".json", ".xlsx", ".html", ".htm"}
IGNORED = {
    "script",
    "style",
    "nav",
    "footer",
    "header",
    "aside",
    "form",
    "noscript",
    "template",
    "svg",
    "iframe",
}
BLOCK = {
    "p",
    "div",
    "section",
    "article",
    "main",
    "li",
    "tr",
    "br",
    "h1",
    "h2",
    "h3",
    "h4",
    "title",
}


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.buffer = []
        self.rows = []
        self.heading = "body"
        self.tag = ""
        self.meta = {}

    def flush(self):
        text = " ".join(" ".join(self.buffer).split())
        self.buffer.clear()
        if not text:
            return
        if self.tag == "title":
            self.meta["title"] = text[:240]
        else:
            if self.tag in {"h1", "h2", "h3", "h4"}:
                self.heading = text[:120]
            self.rows.append(
                Passage(f"{self.heading} / block {len(self.rows) + 1}", text)
            )

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if (
            self.hidden
            or tag in IGNORED
            or "hidden" in attrs
            or attrs.get("aria-hidden") == "true"
        ):
            if tag not in {
                "area",
                "base",
                "br",
                "col",
                "embed",
                "hr",
                "img",
                "input",
                "link",
                "meta",
                "param",
                "source",
                "track",
                "wbr",
            }:
                self.hidden.append(tag)
            return
        if tag in BLOCK:
            self.flush()
            self.tag = tag
        if tag == "html":
            self.meta["language"] = attrs.get("lang") or ""
        if tag == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            field = {
                "article:published_time": "published",
                "citation_publication_date": "published",
                "citation_title": "title",
                "og:site_name": "organization",
                "author": "author",
            }.get(key)
            if field:
                self.meta[field] = (attrs.get("content") or "")[:240]

    def handle_endtag(self, tag):
        if self.hidden:
            if tag in self.hidden:
                del self.hidden[len(self.hidden) - 1 - self.hidden[::-1].index(tag) :]
            return
        if tag in BLOCK:
            self.flush()
            self.tag = ""

    def handle_data(self, data):
        if not self.hidden:
            self.buffer.append(data)


def xml(raw):
    # Expat recognizes encoding declarations and UTF-16 before invoking handlers.
    guard = expat.ParserCreate()

    def reject(*_):
        raise ValueError("Document type definitions are disabled.")

    guard.StartDoctypeDeclHandler = reject
    guard.Parse(raw, True)
    return ET.fromstring(raw)


def office(data, suffix):
    ns = "{*}"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = z.infolist()
        if (
            len(entries) > 1000
            or sum(x.file_size for x in entries) > 12_000_000
            or any(x.flag_bits & 1 or x.file_size > 4_000_000 for x in entries)
            or len(set(z.namelist())) != len(entries)
        ):
            raise ValueError("Office container exceeds safety limits.")
        if suffix == ".docx":
            doc = xml(z.read("word/document.xml"))
            section = "document"
            for n, p in enumerate(doc.iterfind(".//" + ns + "p"), 1):
                value = "".join(t.text or "" for t in p.iterfind(".//" + ns + "t"))
                style = p.find("./{*}pPr/{*}pStyle")
                if style is not None and any(
                    "heading" in v.lower() for v in style.attrib.values()
                ):
                    section = value[:100]
                yield Passage(f"{section} / paragraph {n}", value)
            return
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = [
                "".join(t.text or "" for t in si.iterfind(".//{*}t"))
                for si in xml(z.read("xl/sharedStrings.xml")).findall("{*}si")
            ]
        for name in sorted(
            n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)
        ):
            sheet = xml(z.read(name))
            for row in sheet.iterfind(".//{*}sheetData/{*}row"):
                values = []
                for cell in row.findall("{*}c"):
                    v = cell.findtext("{*}v", "")
                    if cell.get("t") == "s" and v.isdecimal() and int(v) < len(shared):
                        v = shared[int(v)]
                    elif cell.get("t") == "inlineStr":
                        v = "".join(t.text or "" for t in cell.iterfind(".//{*}t"))
                    if v:
                        values.append(f"{cell.get('r', '?')}={v}")
                yield Passage(
                    f"{PurePosixPath(name).stem} / row {row.get('r', '?')}",
                    " | ".join(values),
                )


def json_rows(obj, path="$", depth=0):
    if depth > 24:
        raise ValueError("JSON nesting exceeds extraction limit.")
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from json_rows(v, f"{path}[{json.dumps(k[:100])}]", depth + 1)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from json_rows(v, f"{path}[{i}]", depth + 1)
    else:
        yield Passage(path, str(obj))


def plain_rows(text, suffix):
    if suffix == ".json":
        yield from json_rows(strict_json(text))
        return
    if suffix == ".csv":
        reader = csv.reader(io.StringIO(text))
        header = next(reader, [])
        for row in reader:
            yield Passage(
                f"row ending at line {reader.line_num}",
                " | ".join(
                    f"{header[i] if i < len(header) else i + 1}={v}"
                    for i, v in enumerate(row)
                ),
            )
        return
    heading = ""
    for n, line in enumerate(text.splitlines(), 1):
        if suffix == ".md" and line.startswith("#"):
            heading = line.lstrip("# ")[:100] + " / "
        yield Passage(f"{heading}line {n}", line.strip())


def parse(name, data, *, uri=None, provider="local"):
    suffix = Path(name).suffix.casefold()
    if suffix not in FORMATS or len(data) > MAX_BYTES or not data:
        raise ValueError("Unsupported format, empty document, or byte limit exceeded.")
    meta, issues = {}, []
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError(
                "PDF extraction requires the optional pypdf package."
            ) from exc
        pdf = PdfReader(io.BytesIO(data), strict=True)
        if pdf.is_encrypted or len(pdf.pages) > 80:
            raise ValueError("Encrypted PDF or PDF page limit exceeded.")

        def pages():
            for n, page in enumerate(pdf.pages, 1):
                text = page.extract_text() or ""
                if not text.strip():
                    issues.append(f"Page {n} has no extractable text.")
                yield Passage(f"page {n}", text)

        rows = pages()
    elif suffix in {".docx", ".xlsx"}:
        rows = office(data, suffix)
    else:
        decoded = data.decode("utf-8-sig")
        if suffix in {".html", ".htm"}:
            parser = PageParser()
            parser.feed(decoded)
            parser.close()
            parser.flush()
            rows, meta = parser.rows, parser.meta
        else:
            rows = plain_rows(decoded, suffix)
    passages, count = [], 0
    for p in rows:
        if not p.text.strip():
            continue
        # Split on whitespace only, preserving exact text inside each excerpt.
        for match in re.finditer(r".{1,1400}(?:\s+|$)|\S+", p.text, re.S):
            part = match.group().strip()
            if len(part) > 1600:
                issues.append("Unbroken text outside the extraction limit was omitted.")
                continue
            if count + len(part) > MAX_TEXT or len(passages) >= 1300:
                issues.append("Extraction stopped at the passage or character limit.")
                break
            passages.append(Passage(p.location[:240], part))
            count += len(part)
        else:
            continue
        break
    if not passages:
        raise ValueError("No readable passages. Supply text or an OCR transcript.")
    for p in passages[:50]:
        for label, field in (
            ("published", "published"),
            ("announced", "event"),
            ("available from", "effective"),
            ("effective", "effective"),
        ):
            match = re.search(r"(?im)^" + label + r"\s*:\s*(\d{4}-\d\d-\d\d)\b", p.text)
            if match:
                meta.setdefault(field, match.group(1))
    return Source(
        uri or "doc://approved/" + quote(name, safe="/"),
        meta.get("title") or name,
        passages,
        provider,
        organization=meta.get("organization", ""),
        published=meta.get("published"),
        event=meta.get("event"),
        effective=meta.get("effective"),
        language=meta.get("language", ""),
        metadata={
            "issues": list(dict.fromkeys(issues)),
            "author": meta.get("author", ""),
        },
    )


def snapshots(workspace):
    """Read eligible ordinary files under one explicitly selected directory."""
    root = Path(workspace).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Workspace must be a directory.")
    files, total, entries = {}, 0, 0
    for parent, dirs, names in os.walk(root, followlinks=False):

        def eligible(name):
            p = Path(parent, name)
            attrs = p.lstat()
            return (
                not name.startswith(".")
                and not p.is_symlink()
                and not getattr(attrs, "st_file_attributes", 0)
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and p.resolve(strict=True).is_relative_to(root)
            )

        entries += len(names) + len(dirs)
        if entries > 5000:
            raise ValueError("Workspace exceeds the directory entry limit.")
        dirs[:] = sorted(d for d in dirs if eligible(d))
        for name in sorted(names):
            path = Path(parent, name)
            if (
                path.suffix.lower() not in FORMATS
                or not eligible(name)
                or not path.is_file()
            ):
                continue
            if len(files) >= 64 or path.stat().st_size > MAX_BYTES:
                raise ValueError(
                    "Workspace exceeds the file count or document byte limit."
                )
            with path.open("rb") as f:
                data = f.read(MAX_BYTES + 1)
            total += len(data)
            if len(data) > MAX_BYTES or total > 16_000_000:
                raise ValueError("Workspace exceeds the snapshot byte limit.")
            files[path.relative_to(root).as_posix()] = data
    return files
