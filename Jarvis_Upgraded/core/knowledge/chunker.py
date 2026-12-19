"""
core/knowledge/chunker.py — split a document into overlapping passages small enough to search and quote.

Heading sections → paragraphs → sentences → a forced cut, with a hard cap on both words and characters, and a short
overlap so a fact that straddles two passages is still found.

Adapted from OpenJarvis (https://github.com/open-jarvis/OpenJarvis), src/openjarvis/connectors/chunker.py
(SemanticChunker, document path), Apache License 2.0 (see THIRD_PARTY_NOTICES.md). Changes for JARVIS: documents only
(no email/message types), Markdown "#".."###" headings kept as each passage's heading, smaller defaults for
passages read aloud.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_SENTENCE_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z0-9"(\[])')
_SENTENCE_END = re.compile(r"[.!?](?:\s|$)")
_HEADING = re.compile(r"(?m)^(#{1,3})\s+(.+?)\s*#*\s*$")


@dataclass
class Passage:
    text: str
    heading: str = ""
    index: int = 0


def _words(text: str) -> int:
    return len(text.split())


def _merge(segments: list[str], max_words: int, max_chars: int, sep: str) -> list[str]:
    out, cur, w, c = [], [], 0, 0
    for seg in segments:
        sw, sc = _words(seg), len(seg)
        if cur and (w + sw > max_words or c + len(sep) + sc > max_chars):
            out.append(sep.join(cur))
            cur, w, c = [seg], sw, sc
        else:
            cur.append(seg)
            w, c = w + sw, c + (len(sep) if len(cur) > 1 else 0) + sc
    if cur:
        out.append(sep.join(cur))
    return out


def _force_split(text: str, max_words: int, max_chars: int) -> list[str]:
    rest, out = text.strip(), []
    while rest:
        if len(rest) <= max_chars and _words(rest) <= max_words:
            out.append(rest)
            break
        end = min(max_chars, len(rest))
        while end > 1 and _words(rest[:end]) > max_words:
            end = max(1, int(end * 0.9))
        window = rest[:end]
        ends = list(_SENTENCE_END.finditer(window))
        cut = ends[-1].end() if ends else (window.rfind(" ", len(window) // 2) + 1 or len(window))
        piece = rest[:cut].strip() or rest[:max(cut + 1, end)].strip()
        out.append(piece)
        rest = rest[max(cut, len(piece)):].strip()
    return out


def _sections(text: str) -> list[tuple[str, str]]:
    marks = list(_HEADING.finditer(text))
    if not marks:
        return [("", text)]
    out = [("", text[:marks[0].start()])] if marks[0].start() > 0 else []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.group(2).strip(), text[m.end():end]))
    return out


def chunk(text: str, max_words: int = 180, max_chars: int | None = None, overlap_words: int = 30) -> list[Passage]:
    max_chars = max_chars or max_words * 7
    content_words = max(1, max_words - overlap_words)
    passages: list[Passage] = []
    for heading, body in _sections(text or ""):
        paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        pieces: list[str] = []
        for p in paras:
            if _words(p) <= content_words and len(p) <= max_chars:
                pieces.append(p)
                continue
            sentences = [s.strip() for s in _SENTENCE_SPLIT.split(p) if s.strip()]
            for s in _merge(sentences, content_words, max_chars, " "):
                pieces += _force_split(s, content_words, max_chars)
        merged = _merge(pieces, content_words, max_chars, "\n\n")
        for i, body_text in enumerate(merged):
            if i and overlap_words:
                tail = " ".join(merged[i - 1].split()[-overlap_words:])[-overlap_words * 8:]
                body_text = f"{tail} {body_text}"
            passages.append(Passage(text=body_text, heading=heading))
    for i, p in enumerate(passages):
        p.index = i
    return passages
