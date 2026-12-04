"""Repository indexing with content-addressed, bounded structural summaries."""

import ast
import json
import re
import tomllib
from collections import Counter
from pathlib import PurePosixPath

from .schemas import TaskError
from .workspace import MAX_FILE, SOURCE, digest

LANG = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".html": "HTML",
    ".css": "CSS",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".java": "Java",
    ".sql": "SQL",
    ".rs": "Rust",
    ".go": "Go",
}
BUILDS = {
    "pyproject.toml",
    "package.json",
    "build.gradle.kts",
    "Cargo.toml",
    "go.mod",
    "requirements.txt",
}
FRAMEWORKS = {
    "flask",
    "django",
    "fastapi",
    "react",
    "next",
    "vue",
    "express",
    "sqlalchemy",
    "android",
    "ktor",
}
FUN = (ast.FunctionDef, ast.AsyncFunctionDef)


def note(kind, line, text, **extra):
    return {"kind": kind, "line": line, "text": text, **extra}


def python_facts(text, file):
    data = {
        "symbols": [],
        "imports": [],
        "references": set(),
        "strings": set(),
        "routes": [],
        "findings": [],
        "implementations": [],
        "entry": False,
        "dynamic": False,
    }
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError) as e:
        data["findings"].append(
            note("syntax_error", getattr(e, "lineno", 1), "Python parser rejected this source.")
        )
        return data
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            data["imports"].extend(a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            base = "." * n.level + (n.module or "")
            data["imports"].append(base)
            data["references"].update(a.name for a in n.names)
            if n.level or not n.module:
                data["imports"].extend(
                    base + ("" if base.endswith(".") else ".") + a.name for a in n.names
                )
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            data["references"].add(n.id)
        elif isinstance(n, ast.Attribute):
            data["references"].add(n.attr)
        elif (
            isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and len(n.value) < 100
            and n.value.isidentifier()
        ):
            data["strings"].add(n.value)
        if isinstance(n, ast.Call):
            name = ast.unparse(n.func)
            if name.split(".")[-1] in {
                "getattr",
                "import_module",
                "__import__",
                "globals",
                "locals",
                "entry_points",
            }:
                data["dynamic"] = True
            if (
                name in {"bytearray", "bytes", "list"}
                and n.args
                and isinstance(n.args[0], ast.Constant)
                and type(n.args[0].value) is int
                and n.args[0].value >= 10_000_000
            ):
                data["findings"].append(
                    note(
                        "large_allocation",
                        n.lineno,
                        "Large literal allocation; measure peak memory with representative inputs.",
                    )
                )
        if isinstance(n, (ast.For, ast.AsyncFor)) and any(
            isinstance(k, (ast.For, ast.AsyncFor)) for child in n.body for k in ast.walk(child)
        ):
            data["findings"].append(
                note(
                    "nested_iteration",
                    n.lineno,
                    "Nested loops may multiply work. Measure with varying input sizes.",
                )
            )
        if isinstance(n, ast.ExceptHandler) and len(n.body) == 1 and isinstance(n.body[0], ast.Pass):
            data["findings"].append(
                note(
                    "swallowed_error",
                    n.lineno,
                    "The exception handler discards the failure without reporting it.",
                )
            )
        if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Subscript):
            data["findings"].append(
                note(
                    "shared_update",
                    n.lineno,
                    "Read-modify-write on an indexed value; verify ownership if workers can share it.",
                )
            )
        if isinstance(n, FUN):
            block = n.body
            if (
                len(block) == 1
                and isinstance(block[0], ast.Return)
                and isinstance(block[0].value, ast.Call)
            ):
                call = block[0].value
                if (
                    not call.keywords
                    and [k.id for k in call.args if isinstance(k, ast.Name)]
                    == [a.arg for a in n.args.args]
                    and all(isinstance(k, ast.Name) for k in call.args)
                ):
                    data["findings"].append(
                        note(
                            "forwarding_wrapper",
                            n.lineno,
                            f"{n.name} delegates without changing its arguments. Check API and adapter contracts before consolidation.",
                        )
                    )
            calls = {}
            for stmt in block:
                value = getattr(stmt, "value", None)
                if isinstance(value, ast.Call):
                    fn = ast.unparse(value.func)
                    key = ast.dump(value)
                    if key in calls and fn.split(".")[-1] in {
                        "complete",
                        "embed",
                        "embedding",
                        "initialize",
                        "connect",
                        "load_model",
                        "Client",
                    }:
                        data["findings"].append(
                            note(
                                "repeated_call",
                                stmt.lineno,
                                f"Repeated {fn} call with identical syntax. Verify freshness requirements and compare cost.",
                            )
                        )
                    calls[key] = stmt.lineno
            complexity = 1 + sum(
                isinstance(
                    k, (ast.If, ast.For, ast.While, ast.ExceptHandler, ast.IfExp, ast.comprehension)
                )
                for k in ast.walk(n)
            )
            if complexity >= 9:
                data["findings"].append(
                    note(
                        "complexity",
                        n.lineno,
                        f"{n.name} has {complexity} measured decision paths (approximation).",
                    )
                )
            if isinstance(n, ast.AsyncFunctionDef):
                for k in ast.walk(n):
                    if isinstance(k, ast.Call) and ast.unparse(k.func) in {
                        "time.sleep",
                        "requests.get",
                        "requests.post",
                    }:
                        data["findings"].append(
                            note(
                                "blocking_async",
                                k.lineno,
                                f"Synchronous call inside async {n.name}; check event-loop latency.",
                            )
                        )
            body = [
                k
                for k in n.body
                if not (
                    isinstance(k, ast.Expr)
                    and isinstance(k.value, ast.Constant)
                    and isinstance(k.value.value, str)
                )
            ]
            if body and (
                isinstance(body[0], ast.Pass)
                or (isinstance(body[0], ast.Raise) and "NotImplementedError" in ast.unparse(body[0]))
            ):
                data["findings"].append(
                    note(
                        "placeholder", body[0].lineno, f"Inspect incomplete implementation of {n.name}."
                    )
                )
            if body:
                sig = [a.arg for a in n.args.args]
                key = digest((repr(sig) + "".join(ast.dump(k) for k in body)).encode())
                data["implementations"].append((key, n.name, n.lineno))
            for d in n.decorator_list:
                if (
                    isinstance(d, ast.Call)
                    and isinstance(d.func, ast.Attribute)
                    and d.func.attr in {"get", "post", "put", "delete", "patch", "route", "websocket"}
                    and d.args
                    and isinstance(d.args[0], ast.Constant)
                ):
                    data["routes"].append(
                        {
                            "method": d.func.attr.upper(),
                            "path": str(d.args[0].value)[:140],
                            "line": n.lineno,
                        }
                    )
        for attr in ("body", "orelse", "finalbody"):
            block = getattr(n, attr, None)
            if isinstance(block, list):
                for i, stmt in enumerate(block[:-1]):
                    if isinstance(stmt, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                        data["findings"].append(
                            note(
                                "unreachable",
                                block[i + 1].lineno,
                                "Control flow terminates before this statement.",
                                classification="confirmed unused",
                            )
                        )
                        break
        if (
            isinstance(n, ast.If)
            and isinstance(n.test, ast.Constant)
            and n.test.value is False
            and n.body
        ):
            data["findings"].append(
                note(
                    "unreachable",
                    n.body[0].lineno,
                    "This branch has a literal false condition.",
                    classification="confirmed unused",
                )
            )
    for n in tree.body:
        if isinstance(n, (*FUN, ast.ClassDef)):
            data["symbols"].append(
                {
                    "name": n.name,
                    "line": n.lineno,
                    "kind": type(n).__name__,
                    "decorated": bool(n.decorator_list),
                }
            )
        if isinstance(n, ast.If) and "__main__" in ast.unparse(n.test):
            data["entry"] = True
    return data


# Cache summaries only; source text never becomes a cache key or a cached value.
from collections import OrderedDict
from threading import Lock

_cache = OrderedDict()
_lock = Lock()


def facts(path, raw, text):
    ext = PurePosixPath(path).suffix.lower()
    name = PurePosixPath(path).name
    key = (ext, name if name in BUILDS else "", digest(raw))
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key], True
    if ext in {".py", ".pyi"}:
        d = python_facts(text, path)
    else:
        d = {"symbols": [], "imports": [], "routes": [], "findings": [], "entry": False}
    d["dependencies"] = []
    d["config_refs"] = set()
    d["tables"] = (
        re.findall(r'(?i)\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?["\x60\[]?(\w+)', text)[:80]
        if ext == ".sql"
        else []
    )
    if ext in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".kt", ".kts", ".java"}:
        d["imports"] = re.findall(
            r"""(?:\bfrom\s+|\brequire\(\s*|\bimport\s*)["']([^"'\n]+)["']""", text
        )[:150]
        for m in re.finditer(r"\b(?:function|class|interface|fun)\s+(\w+)", text):
            d["symbols"].append(
                {"name": m[1], "line": text.count("\n", 0, m.start()) + 1, "kind": "declaration"}
            )
        for m in re.finditer(r"""(?:app|router)\.(get|post|patch|delete|put)\(\s*["']([^"']+)""", text):
            d["routes"].append(
                {"method": m[1].upper(), "path": m[2], "line": text.count("\n", 0, m.start()) + 1}
            )
    if ext in {".json", ".toml", ".yaml", ".yml", ".ini", ".cfg"}:
        d["config_refs"] = set(re.findall(r"\b[A-Za-z_]\w{1,80}\b", text))
    try:
        if name == "pyproject.toml":
            project = tomllib.loads(text).get("project", {})
            if not isinstance(project.get("dependencies", []), list) or not all(
                isinstance(x, str) for x in project.get("dependencies", [])
            ):
                raise ValueError("Invalid dependencies")
            d["dependencies"] = list(project.get("dependencies", []))
            d["entry"] = bool(project.get("scripts") or project.get("entry-points"))
            d["python_requirement"] = project.get("requires-python")
        elif name == "package.json":
            pkg = json.loads(text)
            d["dependencies"] = [
                f"{k}@{v}"
                for group in ("dependencies", "devDependencies")
                for k, v in pkg.get(group, {}).items()
            ]
            d["entry"] = bool(pkg.get("main") or pkg.get("bin") or pkg.get("scripts"))
        elif name == "requirements.txt":
            d["dependencies"] = [
                s.split("#")[0].strip()
                for s in text.splitlines()
                if re.match(r"^[\w.-]+(?:[<>=~!;\[]|$)", s)
            ]
    except (ValueError, TypeError, AttributeError, RecursionError):
        d["findings"].append(note("manifest", 1, "Manifest could not be parsed."))
    with _lock:
        _cache[key] = d
        while len(_cache) > 128:
            _cache.popitem(last=False)
    return d, False


def inventory(ws, focus=""):
    entries = sorted((p, n) for p, n in ws.walk() if PurePosixPath(p).suffix.lower() in SOURCE)
    terms = re.findall(r"[a-z]{3,}", focus.lower())
    entries.sort(
        key=lambda e: (
            -sum(t in e[0].lower() for t in terms),
            PurePosixPath(e[0]).name not in BUILDS,
            e[0],
        )
    )
    limits = ws.limits
    result = {}
    hits = 0
    omitted = 0
    for path, size in entries[:600]:
        if size > MAX_FILE:
            omitted += 1
            continue
        try:
            raw, source = ws.source(path)
            details, hit = facts(path, raw, source)
        except (TaskError, OSError, RecursionError, OverflowError):
            ws.budget.check()
            omitted += 1
            continue
        hits += hit
        result[path] = {**details, "sha256": digest(raw), "bytes": size}
    if omitted or len(entries) > 600:
        limits.append(
            f"{omitted + max(0, len(entries) - 600)} source candidates excluded by access, parser or resource limits."
        )
    return result, hits


def overview(idx):
    return {
        "files": len(idx),
        "languages": dict(
            Counter(LANG.get(PurePosixPath(p).suffix, "configuration/documentation") for p in idx)
        ),
        "frameworks": sorted(
            {
                f
                for d in idx.values()
                for s in d["imports"] + d["dependencies"]
                for f in FRAMEWORKS
                if re.split(r"[\W_]", s.lower())[0] == f
            }
        ),
        "entries": [
            p
            for p, d in idx.items()
            if d["entry"]
            or PurePosixPath(p).name in {"main.py", "__main__.py", "index.html", "AndroidManifest.xml"}
        ],
        "tests": [p for p in idx if is_test(p)][:100],
        "build_files": [p for p in idx if PurePosixPath(p).name in BUILDS],
        "endpoints": [dict(path=p, route=r) for p, d in idx.items() for r in d["routes"]][:100],
        "tables": [{"file": p, "table": t} for p, d in idx.items() for t in d["tables"]][:100],
    }


def is_test(path):
    leaf = PurePosixPath(path).name
    return (
        leaf.startswith("test_")
        or leaf.endswith("_test.py")
        or ".test." in leaf
        or ".spec." in leaf
        or "tests" in PurePosixPath(path).parts
    )
