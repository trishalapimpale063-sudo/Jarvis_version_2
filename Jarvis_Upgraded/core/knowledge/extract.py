"""
core/knowledge/extract.py — plain text from the files JARVIS can index.

Text and code files are read directly; HTML loses its tags; PDF needs pypdf and Word needs python-docx (both optional
in requirements.txt): without them those files are skipped and reported, never guessed at.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".org", ".tex", ".log", ".csv", ".tsv", ".json", ".yaml", ".yml",
            ".toml", ".ini", ".cfg", ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".hpp", ".cs",
            ".go", ".rs", ".rb", ".php", ".kt", ".swift", ".sql", ".sh", ".ps1", ".bat", ".r", ".m", ".ipynb"}
HTML_EXT = {".html", ".htm", ".xhtml"}
PDF_EXT, DOCX_EXT = {".pdf"}, {".docx"}
SUPPORTED = TEXT_EXT | HTML_EXT | PDF_EXT | DOCX_EXT
MAX_BYTES = 20 * 1024 * 1024


class Unsupported(Exception):
    pass


def _html_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<\s*(br|/p|/div|/li|/h[1-6]|/tr)\s*/?>", "\n", raw)
    return html.unescape(re.sub(r"<[^>]+>", " ", raw))


def _notebook_text(raw: str) -> str:
    import json
    try:
        cells = json.loads(raw).get("cells", [])
    except ValueError:
        return raw
    return "\n\n".join("".join(c.get("source", [])) for c in cells if isinstance(c, dict))


def text_of(path: Path) -> str:
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise Unsupported(f"{ext or 'no extension'} files are not indexed")
    if path.stat().st_size > MAX_BYTES:
        raise Unsupported("larger than 20 MB")
    if ext in PDF_EXT:
        try:
            from pypdf import PdfReader
        except ImportError:
            raise Unsupported("PDF needs the optional pypdf package (pip install pypdf)")
        reader = PdfReader(str(path))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    if ext in DOCX_EXT:
        try:
            from docx import Document
        except ImportError:
            raise Unsupported("Word files need the optional python-docx package (pip install python-docx)")
        doc = Document(str(path))
        parts = []
        for p in doc.paragraphs:
            style = (p.style.name or "").lower() if p.style is not None else ""
            level = re.search(r"heading\s*(\d)", style)
            parts.append(("#" * min(3, int(level.group(1))) + " " if level else "") + p.text)
        return "\n\n".join(parts)
    raw = path.read_text(encoding="utf-8", errors="replace")
    if ext in HTML_EXT:
        return _html_text(raw)
    if ext == ".ipynb":
        return _notebook_text(raw)
    return raw
