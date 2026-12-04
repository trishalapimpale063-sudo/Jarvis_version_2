"""Execute a reviewed finite subset of Python arithmetic regression tests.

Compilation happens only for validated expression trees with bounded numeric arguments.
Repository modules, imports and arbitrary test statements are never executed.
"""

import ast
import copy
import math
import re

from .index import is_test

OPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)
ALLOWED = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.UAdd,
    ast.USub,
    ast.Name,
    ast.Load,
    ast.Constant,
    *OPS,
)


def number(x):
    return type(x) in (float, int) and abs(x) <= 1_000_000 and math.isfinite(x)


def literal(node):
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and number(node.operand.value)
    ):
        return -node.operand.value
    if isinstance(node, ast.Constant) and number(node.value):
        return node.value
    raise ValueError("Expected a bounded numeric literal.")


def function_map(text):
    tree = ast.parse(text)
    funcs = {}
    for n in tree.body:
        if (
            isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Constant)
            and isinstance(n.value.value, str)
        ):
            continue
        if (
            not isinstance(n, ast.FunctionDef)
            or n.decorator_list
            or n.returns
            or getattr(n, "type_params", [])
            or n.name in funcs
        ):
            raise ValueError("Unsupported module-level behavior.")
        a = n.args
        if (
            a.defaults
            or a.kwonlyargs
            or a.kwarg
            or a.vararg
            or a.posonlyargs
            or any(x.annotation for x in a.args)
        ):
            raise ValueError("Unsupported signature.")
        body = n.body[1:] if ast.get_docstring(n) is not None else n.body
        if len(body) != 1 or not isinstance(body[0], ast.Return):
            raise ValueError("Expected a single return.")
        args = [x.arg for x in a.args]
        expr = body[0].value
        nodes = list(ast.walk(expr))
        if len(nodes) > 64 or any(
            not isinstance(x, ALLOWED)
            or isinstance(x, ast.Name)
            and x.id not in args
            or isinstance(x, ast.Constant)
            and not number(x.value)
            for x in nodes
        ):
            raise ValueError("Unsupported expression.")
        funcs[n.name] = (args, expr)
    return funcs


def test_cases(ws, idx):
    cases, skipped = [], []
    for p in idx:
        if not is_test(p) or not p.endswith(".py"):
            continue
        try:
            _, src = ws.source(p)
            tree = ast.parse(src)
            imports, group, names = {}, [], set()
            for n in tree.body:
                if (
                    isinstance(n, ast.Expr)
                    and isinstance(n.value, ast.Constant)
                    and isinstance(n.value.value, str)
                ):
                    continue
                if isinstance(n, ast.ImportFrom) and not n.level and n.module:
                    name = n.module.replace(".", "/") + ".py"
                    paths = [q for q in (name, "src/" + name) if q in idx]
                    if len(paths) != 1:
                        raise ValueError
                    for a in n.names:
                        local = a.asname or a.name
                        if local in imports or local in names or local == "*":
                            raise ValueError
                        imports[local] = (paths[0], a.name)
                    continue
                if (
                    not isinstance(n, ast.FunctionDef)
                    or not n.name.startswith("test_")
                    or n.decorator_list
                    or (
                        n.args.args
                        or n.args.kwonlyargs
                        or n.args.posonlyargs
                        or n.args.vararg
                        or n.args.kwarg
                    )
                    or n.returns
                    or n.name in names
                    or n.name in imports
                ):
                    raise ValueError
                names.add(n.name)
                for stmt in n.body:
                    cmp = stmt.test if isinstance(stmt, ast.Assert) and stmt.msg is None else None
                    if (
                        not isinstance(cmp, ast.Compare)
                        or len(cmp.ops) != 1
                        or not isinstance(cmp.ops[0], ast.Eq)
                    ):
                        raise ValueError
                    call = cmp.left
                    if (
                        not isinstance(call, ast.Call)
                        or not isinstance(call.func, ast.Name)
                        or call.keywords
                    ):
                        raise ValueError
                    path, fn = imports[call.func.id]
                    group.append(
                        {
                            "test": f"{p}:{stmt.lineno}",
                            "file": path,
                            "symbol": fn,
                            "args": [literal(a) for a in call.args],
                            "expected": literal(cmp.comparators[0]),
                        }
                    )
            cases.extend(group)
        except (ValueError, KeyError, SyntaxError, TypeError):
            skipped.append(p)
    return cases, skipped


def evaluate(args, expr, case):
    if (
        len(case["args"]) != len(args)
        or not all(number(x) for x in case["args"])
        or not number(case["expected"])
    ):
        raise ValueError("Unsupported numeric regression example.")
    # The whitelist above excludes calls, attributes, subscriptions, comprehensions and powers.
    code = compile(ast.Expression(expr), "<reviewed arithmetic>", "eval")
    try:
        out = eval(code, {"__builtins__": {}}, dict(zip(args, case["args"])))
        if isinstance(out, float) and not math.isfinite(out):
            return {"status": "failed", "error": "non-finite result"}
        return {"status": "passed" if out == case["expected"] else "failed", "actual": out}
    except ArithmeticError as e:
        return {"status": "failed", "error": type(e).__name__}


def verify(ws, idx, extra=()):
    cases, skipped = test_cases(ws, idx)
    if len(extra) > 64:
        raise ValueError("At most 64 explicit examples.")
    for c in extra:
        if (
            not isinstance(c, dict)
            or set(c) != {"file", "symbol", "args", "expected"}
            or not isinstance(c["args"], list)
            or not isinstance(c["symbol"], str)
            or not isinstance(c["file"], str)
        ):
            raise ValueError("Invalid numeric regression example.")
        ws.path(c["file"])
        cases.append({**c, "test": "request example"})
    rows, modules = [], {}
    for case in cases[:300]:
        ws.budget.check()
        p = case["file"]
        try:
            if p not in modules:
                modules[p] = function_map(ws.source(p)[1])
            args, expr = modules[p][case["symbol"]]
            rows.append({**case, **evaluate(args, expr, case)})
        except (ValueError, KeyError, SyntaxError, TypeError, RecursionError):
            rows.append({**case, "status": "blocked"})
    return {
        "runner": "bounded Python expression checks",
        "checks": rows,
        "skipped_files": skipped,
        "truncated": len(cases) > 300,
        "passed": sum(r["status"] == "passed" for r in rows),
        "failed": sum(r["status"] == "failed" for r in rows),
        "blocked": sum(r["status"] == "blocked" for r in rows),
    }


def diagnose(ws, idx, extra=()):
    results = verify(ws, idx, extra)
    failures = [r for r in results["checks"] if r["status"] == "failed"]
    out = {"verification": results, "findings": [], "edits": []}
    if not failures:
        return out
    for path, fn in sorted({(r["file"], r["symbol"]) for r in failures}):
        raw, src = ws.source(path)
        args, expr = function_map(src)[fn]
        tests = [r for r in results["checks"] if r["file"] == path and r["symbol"] == fn]
        out["findings"].append(
            {
                "kind": "reproduced_failure",
                "file": path,
                "line": expr.lineno,
                "text": f"{fn} returns a different value or exception from the regression assertion.",
                "classification": "confirmed behavior mismatch",
                "cases": tests[:12],
            }
        )
        if (
            not isinstance(expr, ast.BinOp)
            or not isinstance(expr.left, ast.Name)
            or not isinstance(expr.right, ast.Name)
        ):
            continue
        candidates = []
        for op in OPS:
            if type(expr.op) is op:
                continue
            candidate = copy.deepcopy(expr)
            candidate.op = op()
            if all(evaluate(args, candidate, t)["status"] == "passed" for t in tests):
                candidates.append(candidate)
        if len(candidates) == 1:
            old = ast.get_source_segment(src, expr)
            new = ast.unparse(candidates[0])
            if old and src.count(old) == 1:
                out["edits"].append(
                    {
                        "path": path,
                        "old": old,
                        "new": new,
                        "rationale": "Only this single arithmetic-operator substitution satisfies every supplied case.",
                        "classification": "probable root cause",
                        "line": expr.lineno,
                    }
                )
    return out


def traceback_evidence(idx, log):
    matches = re.findall(r'File "([^"\n]+)", line (\d+)', log[-12000:])
    frames = []
    for file, line in matches[-12:]:
        file = file.replace("\\", "/")
        paths = [p for p in idx if file == p or file.endswith("/" + p)]
        if len(paths) == 1:
            frames.append({"file": paths[0], "line": int(line)})
    patterns = [
        (r"ModuleNotFoundError|Cannot find module", "dependency resolution"),
        (r"401|403|Unauthorized", "authentication or authorization"),
        (r"IntegrityError|OperationalError|SQLSTATE", "database"),
        (r"TypeError|ReferenceError", "type or binding"),
        (r"TimeoutError|ECONNREFUSED", "network or timeout"),
        (r"MemoryError|out of memory", "memory"),
        (r"race|deadlock", "concurrency"),
        (r"SyntaxError|IndentationError", "syntax"),
        (r"AssertionError", "assertion"),
    ]
    return {
        "classification": "unverified hypothesis",
        "category": next((v for pat, v in patterns if re.search(pat, log, re.I)), "unclassified"),
        "frames": frames,
        "next": "Reproduce with the same inputs and capture the first failing assertion.",
    }


def import_diagnosis(ws, idx, log, frames):
    """Match a missing absolute import to an unambiguous local module exporting every requested name."""
    import difflib
    from pathlib import PurePosixPath

    missing = re.search(r"""ModuleNotFoundError: No module named ['"]([A-Za-z_]\w*)['"]""", log)
    if not missing or not frames:
        return None
    name = missing[1]
    frame = frames[-1]
    path = frame["file"]
    if not path.endswith(".py"):
        return None
    raw, src = ws.source(path)
    try:
        statements = ast.parse(src).body
    except SyntaxError:
        return None
    for n in statements:
        if not (
            isinstance(n, ast.ImportFrom)
            and n.module == name
            and n.level == 0
            and n.lineno == frame["line"]
        ):
            continue
        required = {a.name for a in n.names}
        if "*" in required:
            continue
        candidates = {}
        for target, data in idx.items():
            key = PurePosixPath(target)
            if key.parent.as_posix() not in {".", "src"} or key.suffix != ".py":
                continue
            if required.issubset({s["name"] for s in data["symbols"]}):
                candidates[key.stem] = target
        matches = difflib.get_close_matches(name, candidates, n=2, cutoff=0.72)
        if len(matches) != 1 or matches[0] == name:
            continue
        line = ast.get_source_segment(src, n)
        start = f"from {name} import "
        if line and line.startswith(start) and src.count(line) == 1:
            return {
                "file": path,
                "line": n.lineno,
                "classification": "probable root cause",
                "kind": "unresolved_import",
                "text": f"The traceback names {name}. Local module {candidates[matches[0]]} exports all requested symbols.",
                "edit": {
                    "path": path,
                    "old": line,
                    "new": line.replace(start, f"from {matches[0]} import ", 1),
                },
            }
    return None
