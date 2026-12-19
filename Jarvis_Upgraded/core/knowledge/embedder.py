"""
core/knowledge/embedder.py — meaning vectors from an embedding model running on this PC, when there is one.

Documents never leave the computer: only local servers found by core/providers/local_provider.py are used (Ollama's
nomic-embed-text, mxbai-embed-large, bge-m3, all-minilm ... or any OpenAI-compatible /embeddings endpoint). With no
embedding model, search is by words only (BM25), which still works well for names, terms and phrases.

Adapted from OpenJarvis (https://github.com/open-jarvis/OpenJarvis), src/openjarvis/connectors/embeddings.py
(OllamaEmbedder), Apache License 2.0 (see THIRD_PARTY_NOTICES.md). Changes for JARVIS: OpenAI-compatible endpoint,
model found by discovery instead of configuration, "knowledge_embed_model" setting.
"""
from __future__ import annotations

import re

import numpy as np
import requests

EMBED_NAMES = re.compile(r"embed|bge-|e5-|minilm|gte-|arctic-embed", re.I)
BATCH = 32


class Embedder:
    def __init__(self, base: str, model: str):
        self.base, self.model = base, model

    @property
    def name(self) -> str:
        return self.model

    def embed(self, texts: list[str]) -> np.ndarray:
        out = []
        for i in range(0, len(texts), BATCH):
            r = requests.post(self.base + "/embeddings", json={"model": self.model, "input": texts[i:i + BATCH]},
                              timeout=(2.0, 120.0))
            r.raise_for_status()
            data = sorted(r.json().get("data") or [], key=lambda d: d.get("index", 0))
            out += [d["embedding"] for d in data]
        vecs = np.asarray(out, dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        return vecs / np.where(norms == 0, 1.0, norms)


def find() -> Embedder | None:
    """The local embedding model to use, or None. Never raises."""
    try:
        from core.providers import local_provider
        from memory.config_manager import get_pref
        chosen = str(get_pref("knowledge_embed_model", "") or "").strip()
        if chosen.lower() == "off":
            return None
        for s in local_provider.discover():
            names = [m for m in s.models if (m == chosen if chosen else EMBED_NAMES.search(m))]
            if names:
                return Embedder(s.base, names[0])
    except Exception as e:
        print(f"[Knowledge] no local embedding model: {type(e).__name__}: {e}")
    return None


def to_blob(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def from_blob(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
