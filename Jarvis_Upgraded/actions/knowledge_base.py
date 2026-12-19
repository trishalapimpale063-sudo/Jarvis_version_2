"""
actions/knowledge_base.py — "index my notes folder", "what did my notes say about hyperconjugation?"

The model-facing door to core/knowledge: index a folder, search it, list what is indexed, forget a folder.
Answers quote the passage and name the file, so the user can open it and check.
"""
from __future__ import annotations

import threading

from core import knowledge

_indexing = threading.Lock()


def _search(params: dict) -> str:
    query = str(params.get("query") or "").strip()
    if not query:
        return "Say what to look for in your documents."
    k = max(1, min(int(params.get("count") or 5), 10))
    hits = knowledge.search(query, k=k, folder=params.get("path") or None)
    if not hits:
        st = knowledge.status()
        if not st["documents"]:
            return "Nothing is indexed yet. Ask me to index a folder first, for example: index my Documents folder."
        return f"No passage in your {st['documents']} indexed documents matches '{query}'."
    lines = [f"Top {len(hits)} passages from your documents for '{query}' (quote them and name the file):"]
    for i, h in enumerate(hits, 1):
        where = h.path + (f" — {h.heading}" if h.heading else "")
        text = " ".join(h.text.split())
        lines.append(f"[{i}] {where}\n{text[:900]}{'…' if len(text) > 900 else ''}")
    return "\n\n".join(lines)


def _index(params: dict, player=None) -> str:
    path = str(params.get("path") or "").strip()
    if not path:
        return "Say which folder to index, for example: index my Documents folder."
    if not _indexing.acquire(blocking=False):
        return "I am already indexing a folder. Ask again when it is done."
    try:
        def progress(name):
            if player is not None:
                try:
                    player.write_log(f"[knowledge] {name}")
                except Exception:
                    pass
        return knowledge.index(path, progress=progress).summary()
    except (FileNotFoundError, PermissionError) as e:
        return f"Not indexed: {e}"
    finally:
        _indexing.release()


def _status() -> str:
    st = knowledge.status()
    if not st["roots"]:
        return "No folders are indexed yet."
    roots = "\n".join(f"- {r} ({st['folders'].get(r, 0)} documents)" for r in st["roots"])
    meaning = (f"{st['with_meaning']} of {st['passages']} passages also searchable by meaning."
               if st["with_meaning"] else "Search is by words only (no local embedding model was used).")
    return f"Indexed folders:\n{roots}\n{st['documents']} documents, {st['passages']} passages. {meaning}"


def knowledge_action(parameters: dict = None, response=None, player=None, session_memory=None) -> str:
    params = parameters or {}
    action = str(params.get("action") or "search").lower().strip()
    if action == "search":
        return _search(params)
    if action == "index":
        return _index(params, player)
    if action in ("status", "list"):
        return _status()
    if action == "forget":
        path = str(params.get("path") or "").strip()
        if not path:
            return "Say which folder to remove from the index."
        n = knowledge.forget(path)
        return f"Removed {path} from the index ({n} documents). Your files were not touched."
    return f"Unknown action '{action}'. Use search, index, status or forget."


# ── Tool declaration (auto-discovered by core/action_loader.py) ──────────────
TOOL = {
    "name": "knowledge_base",
    "description": ("Searches the user's own indexed notes, documents, PDFs and code by meaning and words, and indexes "
                    "folders. Use it when the user asks what their notes, files or documents say. Quote the passage "
                    "and name the file. Protected files (keys, passwords, .env) are never indexed."),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "search | index | status | forget"},
            "query": {"type": "STRING", "description": "What to look for (search)"},
            "path": {"type": "STRING", "description": "Folder or file to index or forget; optional folder to limit a search"},
            "count": {"type": "INTEGER", "description": "How many passages to return (1-10, default 5)"},
        },
        "required": ["action"],
    },
    "handler": knowledge_action,
}
