"""
Conversation History Manager for JARVIS AI Assistant.
Stores conversations in the existing chronological log, with optional thread IDs.
Distinct from long-term Chat Memory (long_term.json).
"""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
import uuid
from pathlib import Path


def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR = _get_base_dir()
CONV_DIR = BASE_DIR / "memory"
CONV_FILE = CONV_DIR / "conversation_history.json"
_lock = threading.Lock()
_append_lock = threading.Lock()

# Cap in-file message history to prevent unbounded storage while retaining deep history (e.g., 2000 messages)
MAX_SAVED_MESSAGES = 2000


def _ensure_dir():
    try:
        CONV_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


def load_conversation() -> list[dict]:
    """Load persistent conversation history from disk. Returns list of message dicts."""
    _ensure_dir()
    from memory import safe_store
    with _lock:
        # A damaged history file is moved aside and the last backup is used; it is never silently replaced by an empty one.
        data, _source = safe_store.load(CONV_FILE, valid=lambda d: isinstance(d, (dict, list)),
                                        log=lambda m: print(f"[ConversationManager] {m}"))
    if isinstance(data, dict):
        msgs = data.get("messages", [])
        return msgs if isinstance(msgs, list) else []
    if isinstance(data, list):
        return data
    return []


def save_conversation(messages: list[dict], *, refresh_backup=False) -> bool:
    """Save conversation messages list to disk atomically."""
    _ensure_dir()
    with _lock:
        try:
            # Keep up to MAX_SAVED_MESSAGES
            trimmed = messages[-MAX_SAVED_MESSAGES:]
            payload = {
                "session_id": "primary_persistent_thread",
                "updated_at": time.time(),
                "message_count": len(trimmed),
                "messages": trimmed,
            }
            # Atomic replace (no moment without a history file), with the previous good file kept as a backup.
            from memory import safe_store
            safe_store.save(CONV_FILE, payload, valid=lambda d: isinstance(d, (dict, list)),
                            refresh_backup=refresh_backup)
            return True
        except Exception as e:
            print(f"[ConversationManager] Error saving conversation: {e}")
            return False


def append_message(role: str, content: str, epoch: float | None = None, *, thread_id="") -> dict:
    """Append a single message to persistent conversation history and save to disk."""
    if not content or not content.strip():
        return {}
    if epoch is None:
        epoch = time.time()
    ts_str = time.strftime("%H:%M:%S", time.localtime(epoch))

    msg = {
        "id": f"msg_{uuid.uuid4().hex[:10]}",
        "role": role,  # "user" | "assistant" | "system"
        "content": content.strip(),
        "timestamp": ts_str,
        "epoch": epoch,
    }

    if thread_id:
        msg["thread_id"] = thread_id
    with _append_lock:                      # voice and chat threads append at the same time; one must not overwrite the other
        current = load_conversation()
        # Deduplicate consecutive identical messages if sent within 0.5s
        if current:
            last = current[-1]
            if (last.get("role") == role and last.get("content") == msg["content"]
                    and last.get("thread_id", "") == thread_id):
                if abs(epoch - last.get("epoch", 0)) < 0.5:
                    return last

        current.append(msg)
        if not save_conversation(current):
            return {}
    return msg


def new_thread_id():
    return "chat-" + uuid.uuid4().hex


def revision(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def indexed(rows):
    """Each old sidebar entry was a user question. Keep its following replies together.

    Derive stable keys on read without rewriting existing users' files at startup.
    """
    legacy = ""
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            yield "", row
            continue
        key = row.get("thread_id")
        if not isinstance(key, str) or not key:
            if row.get("role") == "user" or not legacy:
                base = "legacy-" + (str(row.get("id") or revision(row)))
                legacy = base
                i = 1
                while legacy in seen:
                    legacy = f"{base}-{i}"
                    i += 1
                seen.add(legacy)
            key = legacy
        yield key, row


def threads(rows):
    groups = {}
    for key, row in indexed(rows):
        if key:
            groups.setdefault(key, []).append(row)
            groups[key] = groups.pop(key)  # most recently continued chat last
    return groups


def delete_thread(thread_id, expected):
    """Delete only the reviewed revision. Serialize with both voice and typed appends."""
    with _append_lock:
        pairs = list(indexed(load_conversation()))
        target = [row for key, row in pairs if key == thread_id]
        if not thread_id or not target or revision(target) != expected:
            return False
        kept = [dict(row, thread_id=key) if key else row for key, row in pairs if key != thread_id]
        return save_conversation(kept, refresh_backup=True)


def clear_conversation() -> bool:
    """Clear conversation history (e.g. when user triggers New Chat)."""
    with _append_lock:
        return save_conversation([])

