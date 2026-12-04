"""Evidence-based architecture, dependency, quality and storage tools."""

import graphlib
import re
import sys
from collections import Counter, defaultdict
from pathlib import PurePosixPath as P

from .index import is_test, note, overview
from .workspace import BACKUP, CACHE, SOURCE, TaskError


def dependency_graph(idx):
    names = {}
    for p in idx:
        if p.endswith(".py"):
            key = p.removesuffix(".py").replace("/", ".").removesuffix(".__init__")
            names[key] = p
            if key.startswith("src."):
                names[key[4:]] = p
    graph = {p: set() for p in idx}
    for p, d in idx.items():
        for imp in d["imports"]:
            if p.endswith(".py"):
                if imp.startswith("."):
                    levels = len(imp) - len(imp.lstrip("."))
                    prefix = list(P(p).parent.parts)
                    if levels > len(prefix):
                        continue
                    imp = ".".join(prefix[: len(prefix) - levels + 1] + [imp.lstrip(".")]).strip(".")
                while imp:
                    if imp in names:
                        graph[p].add(names[imp])
                        break
                    imp = imp.rpartition(".")[0]
            elif imp.startswith("."):
                import posixpath

                key = posixpath.normpath(posixpath.join(str(P(p).parent), imp))
                for k in [key] + [
                    key + e for e in (".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.js")
                ]:
                    if k in idx:
                        graph[p].add(k)
                        break
    return graph


def architecture(idx):
    graph = dependency_graph(idx)
    findings = []
    try:
        tuple(graphlib.TopologicalSorter(graph).static_order())
    except graphlib.CycleError as e:
        cycle = e.args[1]
        findings.append(
            {
                "kind": "import_cycle",
                "text": "Import cycle: " + " -> ".join(cycle),
                "files": cycle,
                "recommendation": "Move the shared contract into a leaf module and rerun import tests.",
            }
        )
    for p, deps in graph.items():
        if len(deps) >= 5:
            findings.append(
                {
                    "kind": "coupling",
                    "file": p,
                    "text": f"Depends directly on {len(deps)} local modules. Review the responsibilities before extracting a boundary.",
                }
            )
    ov = overview(idx)
    return {
        "overview": ov,
        "edges": [[p, q] for p, deps in graph.items() for q in sorted(deps)][:500],
        "findings": findings,
        "plan": [f["recommendation"] for f in findings if "recommendation" in f]
        or ["Record public interfaces and test the affected module before reorganizing it."],
    }


def quality(idx):
    names, strings, configs = set(), set(), set()
    for d in idx.values():
        names.update(d.get("references", ()))
        strings.update(d.get("strings", ()))
        configs.update(d.get("config_refs", ()))
    dynamic = any(d.get("dynamic") for d in idx.values())
    seen = {}
    rows = []
    for p, d in idx.items():
        rows.extend(dict(f, file=p) for f in d["findings"])
        for key, name, line in d.get("implementations", ()):
            if key in seen:
                rows.append(
                    dict(
                        note(
                            "duplicate",
                            line,
                            f"{name} shares its AST body and argument names with {seen[key]}. Review behavioral contracts before consolidation.",
                        ),
                        file=p,
                    )
                )
            else:
                seen[key] = f"{p}:{line}"
        if not p.endswith(".py"):
            continue
        for sym in d["symbols"]:
            n = sym["name"]
            if sym["decorated"] or n in strings or n in configs:
                label = "dynamically referenced"
            elif n in names or is_test(p) or n == "main" and d["entry"]:
                label = "required"
            elif dynamic or not n.startswith("_") or n.startswith("__"):
                label = "insufficient evidence"
            else:
                label = "likely unused"
            rows.append(
                {
                    "kind": "symbol_usage",
                    "classification": label,
                    "file": p,
                    "line": sym["line"],
                    "text": f"{n}: {label}.",
                    "symbol": n,
                }
            )
    graph = dependency_graph(idx)
    imported = {target for deps in graph.values() for target in deps}
    for path, d in idx.items():
        if (
            path.endswith(".py")
            and path not in imported
            and not is_test(path)
            and not d["entry"]
            and P(path).name not in {"__init__.py", "conftest.py", "setup.py", "__main__.py"}
        ):
            rows.append(
                {
                    "kind": "unreferenced_module",
                    "file": path,
                    "classification": "insufficient evidence",
                    "text": "No incoming indexed import. Check CLI entry points, subprocesses and external plugin loading.",
                }
            )
    return rows


def dependencies(idx):
    manifest = {p: d["dependencies"] for p, d in idx.items() if d["dependencies"]}
    imports = sorted(
        {i.split(".")[0] for d in idx.values() for i in d["imports"] if i and not i.startswith(".")}
    )
    issues = []
    pins = defaultdict(set)
    for p, deps in manifest.items():
        for dep in deps:
            if not isinstance(dep, str):
                continue
            pinned = re.fullmatch(r"([\w.-]+)==([\w.-]+)", dep)
            if pinned:
                pins[pinned[1].lower().replace("_", "-")].add(pinned[2])
        spec = idx[p].get("python_requirement")
        if isinstance(spec, str):
            m = re.fullmatch(r">=\s*(\d+)\.(\d+)", spec)
            if m and sys.version_info[:2] < tuple(map(int, m.groups())):
                issues.append(
                    {
                        "kind": "python_version",
                        "file": p,
                        "text": f"Current interpreter is below {spec}.",
                    }
                )
    for name, versions in pins.items():
        if len(versions) > 1:
            issues.append(
                {
                    "kind": "conflicting_pins",
                    "text": f"{name} has multiple exact pins: {', '.join(sorted(versions))}. Check environment scopes.",
                }
            )
    imported_names = {n.lower().replace("_", "-") for n in imports}
    for p, deps in manifest.items():
        if P(p).name in {"requirements.txt", "pyproject.toml"}:
            for dep in deps:
                m = re.match(r"^([A-Za-z0-9_.-]+)", dep)
                if m and m[1].lower().replace("_", "-") not in imported_names:
                    issues.append(
                        {
                            "kind": "dependency_usage_unknown",
                            "file": p,
                            "text": f"No matching import name for {m[1]}. Distribution names, plugins and CLI dependencies require manual verification.",
                        }
                    )
    return {
        "manifests": manifest,
        "imports": imports[:250],
        "issues": issues,
        "lockfiles": [
            p
            for p in idx
            if P(p).name
            in {"package-lock.json", "requirements.lock", "poetry.lock", "uv.lock", "Pipfile.lock"}
        ],
    }


def storage(ws, hash_budget=64 * 1024 * 1024):
    by_size = defaultdict(list)
    totals = Counter()
    dirs = Counter()
    large = []
    files = 0
    for p, size in ws.walk(storage=True):
        comps = {x.lower() for x in P(p).parts}
        ext = P(p).suffix.lower()
        if comps & BACKUP or ext in {".bak", ".backup"}:
            kind = "recovery backup"
        elif comps & CACHE:
            kind = "rebuildable"
        elif ext in {".gguf", ".safetensors", ".onnx", ".pt"}:
            kind = "model weights; verify requirement"
        elif ext in {".db", ".sqlite", ".sqlite3", ".csv"}:
            kind = "user data"
        elif ext in {".pyc", ".whl", ".map"}:
            kind = "generated artifact"
        elif ext in SOURCE or P(p).name.endswith(".lock"):
            kind = "essential candidate"
        else:
            kind = "unknown"
        files += 1
        totals[kind] += size
        dirs[P(p).parts[0]] += size
        large.append((size, p, kind))
        if (
            size > 0
            and ext in SOURCE | {".pyc", ".map", ".whl", ".dll", ".so", ".gguf", ".onnx", ".safetensors"}
            and kind not in {"recovery backup", "user data"}
        ):
            by_size[size].append(p)
    groups = defaultdict(list)
    spent = skipped = 0
    for size, paths in sorted(by_size.items(), reverse=True):
        if len(paths) < 2:
            continue
        if spent + 2 * size > hash_budget:
            skipped += len(paths)
            continue
        for p in paths:
            if spent + size > hash_budget:
                skipped += 1
                continue
            spent += size
            try:
                key = ws.storage_hash(p, size)
            except (TaskError, OSError):
                ws.budget.check()
                skipped += 1
                continue
            groups[key].append(p)
    if skipped:
        ws.limits.append(
            f"{skipped} duplicate candidates exceeded hashing limits or changed during inspection."
        )
    dup = [sorted(group) for group in groups.values() if len(group) > 1]
    return {
        "files": files,
        "bytes": sum(totals.values()),
        "bytes_by_class": dict(totals),
        "hash_bytes_budgeted": spent,
        "duplicate_candidates_skipped": skipped,
        "largest_directories_or_root_files": dict(dirs.most_common(20)),
        "largest": [
            dict(bytes=n, file=p, classification=k) for n, p, k in sorted(large, reverse=True)[:25]
        ],
        "duplicates": dup[:80],
        "cleanup_plan": [
            {
                "paths": g,
                "classification": "potentially redundant",
                "action": "Check consumers, backups and reproducibility; obtain separate approval before cleanup.",
            }
            for g in dup[:20]
        ],
    }


def engineering_plan(idx, objective):
    terms = set(re.findall(r"\w{3,}", objective.lower()))
    graph = dependency_graph(idx)
    ranked = sorted(
        idx,
        key=lambda p: (
            -len(
                terms
                & set(
                    re.findall(
                        r"\w+",
                        (p + " " + " ".join(s["name"] for s in idx[p]["symbols"]))
                        .lower()
                        .replace("_", " "),
                    )
                )
            )
        ),
    )
    files = ranked[:4]
    return {
        "objective": objective,
        "architecture": overview(idx),
        "candidate_files": files,
        "dependents": sorted({p for p, ds in graph.items() if ds.intersection(files)}),
        "constraints": [
            "Preserve public signatures and existing tests.",
            "Use the task and host grants.",
        ],
        "sequence": [
            "Capture current behavior and a failing regression case.",
            "Compare a local edit with an interface change and inspect affected callers.",
            "Review the smallest supported diff.",
            "Run the baseline and regression suites again.",
        ],
        "risks": ["Clients outside the indexed repository may depend on these interfaces."],
        "acceptance": [
            "New behavior has an executable assertion.",
            "Existing baseline checks still pass.",
        ],
        "rollback": "Restore the hash-bound checkpoint after reviewing subsequent edits.",
        "complexity": "Unknown until public callers and reproduction are confirmed.",
    }


def documentation(idx):
    ov = overview(idx)
    lines = [
        "# Repository overview",
        "",
        f"Indexed {len(idx)} eligible source and configuration files.",
        "",
        "## Entry points",
        "",
    ]
    lines.extend("- " + p for p in ov["entries"] or ["No recognized entry point."])
    lines += ["", "## Build and test evidence", ""] + [
        "- " + p for p in ov["build_files"] + ov["tests"] or ["No recognized build file or tests."]
    ]
    lines += ["", "## HTTP interfaces", ""] + [
        f"- {r['route']['method']} {r['route']['path']} ({r['path']}:{r['route']['line']})"
        for r in ov["endpoints"]
    ]
    return {"markdown": "\n".join(lines), "evidence": ov}
