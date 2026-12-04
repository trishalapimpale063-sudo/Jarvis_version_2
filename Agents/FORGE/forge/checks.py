import re
from pathlib import PurePosixPath as P


def contracts(ws, idx):
    routes = {(r["method"], r["path"]) for d in idx.values() for r in d["routes"]}
    tables = {t.lower() for d in idx.values() for t in d["tables"]}
    rows = []
    for path, d in idx.items():
        ext = P(path).suffix.lower()
        if ext not in {".js", ".tsx", ".ts", ".jsx", ".sql", ".md", ".json"}:
            continue
        _, s = ws.source(path)
        if ext in {".js", ".tsx", ".ts", ".jsx"}:
            for m in re.finditer(r"""fetch\(\s*['"](/[^'"]+)['"]\s*\)""", s):
                if routes and ("GET", m[1]) not in routes:
                    rows.append(
                        {
                            "kind": "unmatched_client",
                            "file": path,
                            "line": s.count("\n", 0, m.start()) + 1,
                            "text": f"GET {m[1]} has no indexed exact route. Check prefixes, parameters and external services.",
                        }
                    )
        elif ext == ".sql" and tables:
            for m in re.finditer(r"(?i)\b(?:FROM|JOIN|INTO|UPDATE)\s+(\w+)", s):
                if m[1].lower() not in tables:
                    rows.append(
                        {
                            "kind": "unknown_table",
                            "file": path,
                            "line": s.count("\n", 0, m.start()) + 1,
                            "text": f"Table {m[1]} is absent from indexed CREATE TABLE statements. Verify migrations and attached databases.",
                        }
                    )
        elif ext == ".md":
            for dest in re.findall(r"\[[^\]]+\]\(([\w./-]+\.(?:py|js|ts|md))\)", s):
                import posixpath

                target = posixpath.normpath(str(P(path).parent / dest))
                if target not in idx:
                    rows.append(
                        {
                            "kind": "unresolved_doc_link",
                            "file": path,
                            "text": f"Link to {dest} has no matching indexed file.",
                        }
                    )
        elif ext == ".json" and P(path).name in {"openapi.json", "swagger.json"}:
            import json

            try:
                paths = json.loads(s)["paths"]
                for url, ops in paths.items():
                    for method in ops:
                        if (
                            method.upper() in {"GET", "POST", "PUT", "DELETE", "PATCH"}
                            and (method.upper(), url) not in routes
                        ):
                            rows.append(
                                {
                                    "kind": "unmatched_spec",
                                    "file": path,
                                    "text": f"{method.upper()} {url} has no indexed exact implementation.",
                                }
                            )
            except (KeyError, TypeError, ValueError, AttributeError):
                rows.append(
                    {
                        "kind": "invalid_spec",
                        "file": path,
                        "text": "Could not read an OpenAPI paths mapping.",
                    }
                )
    return {
        "observations": rows[:120],
        "basis": "Static exact matches in indexed files; verify dynamic routes and external schemas.",
    }
