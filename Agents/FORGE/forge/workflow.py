"""Execute permission-checked engineering operations on task-local snapshots."""

import hashlib
import re
import time

from . import analysis
from .checks import contracts
from .gitinfo import git_diff
from .index import inventory, overview
from .isolation import snapshot
from .knowledge import retrieve
from .patching import apply, canonical, proposal, rollback
from .verification import diagnose, import_diagnosis, traceback_evidence, verify
from .workspace import digest


class Session:
    def __init__(self, workspace, request, host):
        self.ws, self.req, self.host = workspace, request, host
        self.index = None
        self.cache_hits = 0
        self.index_time = None

    def indexed(self):
        if self.index is None:
            start = time.perf_counter()
            self.index, self.cache_hits = inventory(self.ws, self.req.objective)
            self.index_time = time.perf_counter() - start
        return self.index

    def run(self, name, inputs):
        ws, req, host = self.ws, self.req, self.host
        query = inputs.get("query", req.objective)
        path = inputs.get("path")
        cases = inputs.get("cases", [])
        if name == "knowledge":
            return {"references": retrieve(query)}
        if name in {"source_reader", "file_metadata", "git_diff"}:
            raw, text = ws.source(path)
            if name == "git_diff":
                return git_diff(ws, path, text)
            out = {"path": path, "bytes": len(raw), "sha256": digest(raw)}
            if name == "source_reader":
                terms = set(re.findall(r"\w{3,}", req.objective.lower()))
                lines = text.splitlines()
                line = max(
                    range(len(lines)),
                    key=lambda i: len(terms & set(re.findall(r"\w+", lines[i].lower()))),
                    default=0,
                )
                start = max(0, line - 8)
                out.update(start_line=start + 1, excerpt="\n".join(lines[start : start + 30])[:4000])
            return out
        if name == "storage":
            return analysis.storage(ws, min(2**31, max(0, host.hash_budget_bytes)))
        if name == "apply_patch":
            changes = apply(ws, inputs["edit"], host.approval, host.state_dir)
            self.index = None
            return changes
        if name == "rollback":
            changes = rollback(ws, inputs["checkpoint"], host.approval, host.state_dir)
            self.index = None
            return changes
        if name == "propose" and "edit" in inputs:
            return {"patches": [proposal(ws, inputs["edit"])]}
        idx = self.indexed()
        if name == "repository_scan":
            return overview(idx)
        if name == "symbols":
            term = inputs.get("query", "").casefold()
            return {
                "symbols": [
                    dict(s, file=p)
                    for p, d in idx.items()
                    for s in d["symbols"]
                    if term in s["name"].casefold()
                ][:300]
            }
        if name == "dependencies":
            return analysis.dependencies(idx)
        if name == "architecture":
            return analysis.architecture(idx)
        if name == "quality":
            rows = analysis.quality(idx)
            rows.sort(key=lambda r: r.get("classification") in {"required", "insufficient evidence"})
            return {"observations": rows[:300], "total": len(rows)}
        if name in {"debug", "propose"}:
            if (
                name == "propose"
                and not inputs.get("cases")
                and not inputs.get("log")
                and not re.search(
                    r"bug|fail|debug|repair|fix|incorrect|wrong|investigate|regression",
                    query,
                    re.I,
                )
            ):
                return {
                    "patches": [],
                    "plan": analysis.engineering_plan(idx, query),
                    "detail": "Supply the intended edit or an expected regression example, or authorize model review of a specific file.",
                }
            d = diagnose(ws, idx, cases)
            if inputs.get("log"):
                d["traceback"] = traceback_evidence(idx, inputs["log"])
                hint = import_diagnosis(ws, idx, inputs["log"], d["traceback"]["frames"])
                if hint:
                    edit = hint.pop("edit")
                    d["findings"].insert(0, hint)
                    d["edits"] = [edit]
                elif d["traceback"]["frames"]:
                    relevant = {f["file"] for f in d["traceback"]["frames"]}
                    d["edits"] = [e for e in d["edits"] if e["path"] in relevant]
            if name == "propose":
                d["patches"] = [proposal(ws, e) for e in d["edits"][:3]]
            return d
        if name == "verify":
            return verify(ws, idx, cases)
        if name == "regression_test":
            if not cases:
                raise ValueError("Supply at least one expected result.")
            checked = verify(ws, idx, cases)
            snippets = []
            for i, c in enumerate(cases):
                mod = c["file"].removesuffix(".py").replace("/", ".").removeprefix("src.")
                if (
                    not all(x.isidentifier() for x in mod.split("."))
                    or not c["symbol"].isidentifier()
                    or any(type(n) not in (int, float) for n in [*c["args"], c["expected"]])
                ):
                    raise ValueError("Invalid regression example.")
                snippets.append(
                    f"from {mod} import {c['symbol']}\n\n\ndef test_regression_{i + 1}():\n    assert {c['symbol']}({', '.join(map(repr, c['args']))}) == {c['expected']!r}\n"
                )
            return {
                "suggested_filename": "test_regression.py",
                "source": "\n\n".join(snippets),
                "current_checks": checked,
                "risk": "Changes to this function can break the supplied boundary cases.",
            }
        if name == "plan":
            return analysis.engineering_plan(idx, query)
        if name == "documentation":
            return analysis.documentation(idx)
        if name == "contracts":
            return contracts(ws, idx)
        if name == "profile":
            return {
                "index_wall_seconds": self.index_time,
                "files": len(idx),
                "eligible_bytes_indexed": sum(d["bytes"] for d in idx.values()),
                "summary_cache_hits": self.cache_hits,
                "candidates": [
                    dict(x, file=p)
                    for p, d in idx.items()
                    for x in d["findings"]
                    if x["kind"]
                    in {
                        "complexity",
                        "blocking_async",
                        "nested_iteration",
                        "large_allocation",
                        "repeated_call",
                    }
                ][:100],
                "scope": "Measured FORGE indexing. Application hotspots require workload measurements.",
            }
        if name == "test_snapshot":
            token, files = snapshot(ws, idx)
            return {
                "sha256": token,
                "files": {p: digest(b) for p, b in files.items()},
                "runner": "isolated Python unittest",
            }
        raise ValueError("Unknown engineering operation.")


def regressed(before, after):
    def identity(row):
        return (row["file"], row["symbol"], tuple(row["args"]), row["expected"])

    passed = {identity(r) for r in after["checks"] if r["status"] == "passed"}
    return [r for r in before["checks"] if r["status"] == "passed" and identity(r) not in passed]


def revision(idx):
    return hashlib.sha256(canonical({p: d["sha256"] for p, d in idx.items()})).hexdigest()
