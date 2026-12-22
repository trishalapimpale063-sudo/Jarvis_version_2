"""
core/traces.py — how every AI model call went: which provider and model, how long it took, whether it failed and why.

One JSON line per call in memory/traces.jsonl ("JARVIS_TRACES_FILE" overrides it), rotated at 5 MB (one old file kept).
No message text, answer text or key is stored: only the task, provider, model, timings, sizes and outcome. Tool calls are
already recorded by core/audit.py; this is the model side.

    summary(hours=24)  per provider/model: calls, failures, median and slowest-5% seconds, and the commonest error
    report(hours=24)   the same as readable text (used by the ai_usage tool and tools/traces_report.py)

Idea and fields adapted from OpenJarvis's traces (https://github.com/open-jarvis/OpenJarvis), src/openjarvis/traces/
store.py and analyzer.py, Apache License 2.0 (see THIRD_PARTY_NOTICES.md). Changes for JARVIS: JSONL beside the audit
log instead of SQLite, and metadata only (no queries or messages) for privacy.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
_lock = threading.Lock()


def path() -> Path:
    env = os.environ.get("JARVIS_TRACES_FILE")
    if env:
        return Path(env)
    from memory.config_manager import get_base_dir
    return get_base_dir() / "memory" / "traces.jsonl"


def record(**fields) -> None:
    """Append one trace. Never raises: tracing must not break an answer."""
    try:
        p = path()
        p.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"t": round(time.time(), 3), **fields}, ensure_ascii=False, default=str)
        with _lock:
            if p.exists() and p.stat().st_size > MAX_BYTES:
                p.replace(p.with_suffix(".1.jsonl"))
            with p.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception as e:
        print(f"[Traces] not recorded: {type(e).__name__}: {e}")


def read(hours: float = 24.0) -> list[dict]:
    since = time.time() - hours * 3600
    out = []
    for p in (path().with_suffix(".1.jsonl"), path()):
        if not p.exists():
            continue
        with p.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get("t", 0) >= since:
                    out.append(row)
    return out


def _pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def summary(hours: float = 24.0) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for row in read(hours):
        groups[(row.get("provider") or "-", row.get("model") or "-")].append(row)
    out = []
    for (prov, model), rows in groups.items():
        secs = [float(r.get("seconds") or 0) for r in rows if r.get("ok")]
        errors = Counter(r.get("error") for r in rows if not r.get("ok"))
        out.append({"provider": prov, "model": model, "calls": len(rows), "failures": sum(errors.values()),
                    "p50": round(_pct(secs, 0.5), 2), "p95": round(_pct(secs, 0.95), 2),
                    "top_error": errors.most_common(1)[0][0] if errors else ""})
    return sorted(out, key=lambda d: -d["calls"])


def report(hours: float = 24.0) -> str:
    rows = summary(hours)
    if not rows:
        return f"No AI model calls were recorded in the last {hours:g} hours."
    lines = [f"AI model calls in the last {hours:g} hours:"]
    for d in rows:
        fail = f", {d['failures']} failed (mostly {d['top_error']})" if d["failures"] else ""
        lines.append(f"- {d['provider']} / {d['model']}: {d['calls']} calls{fail}; typical {d['p50']} s, "
                     f"slowest 5% {d['p95']} s")
    return "\n".join(lines)
