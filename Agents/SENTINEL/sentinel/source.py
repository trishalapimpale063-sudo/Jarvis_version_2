"""Targeted AST, credential and text-configuration checks. No target code imports."""

import ast
import re
import warnings

from .findings import TOKEN
from .schemas import strict_json

SENSITIVE = re.compile(
    r"(?i)(?:password|passwd|client_secret|api[_-]?key|access[_-]?token|private[_-]?key|database_url)(?:$|[^a-z0-9])"
)
ASSIGN = re.compile(
    r"""(?ix)^\s*["']?([\w.-]{1,70})["']?\s*[:=]\s*(?:["']([^"'\r\n]{1,4096})["']|([^\s,#}]{1,4096}))"""
)
PRIVATE = re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")
URI = re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^:/\s]+:[^@\s]+@", re.I)
REFERENCE = re.compile(
    r"^(?:\$\{|\$[A-Z_]|%[A-Z_]+%|os\.|process\.env|vault://|secret://|<[^>]+>$|\*+$)", re.I
)


def plausible(value):
    return (
        isinstance(value, str)
        and bool(value.strip())
        and value.lower()
        not in {"none", "null", "false", "true", "redacted", "changeme-placeholder", "[redacted]"}
        and not REFERENCE.match(value)
    )


def credential(review, line, category):
    review.flag(
        "SEC-LITERAL",
        "HIGH",
        "POTENTIAL",
        category + " appears in local content.",
        "A reusable value could be disclosed to readers of the project.",
        "Remove the literal, use protected credential storage and rotate it if exposure is confirmed.",
        line,
        category,
        "Local pattern or AST literal analysis",
    )


def scan_secrets(name, text, review):
    python = name.lower().endswith(".py")
    reported = set()
    for n, line in enumerate(text.splitlines(), 1):
        category = None
        if PRIVATE.search(line):
            category = "Private key marker"
        elif TOKEN.search(line):
            category = "Token-shaped value"
        elif URI.search(line):
            category = "Connection credential"
        elif not python:
            match = ASSIGN.match(line)
            if match and SENSITIVE.search(match[1]) and plausible(match[2] or match[3]):
                category = "Credential assignment"
        if category:
            reported.add(n)
            credential(review, n, category)
    if name.lower().endswith(".json"):
        try:
            obj = strict_json(text)
        except (ValueError, RecursionError):
            return reported
        pending = [obj]
        while pending:
            item = pending.pop()
            if isinstance(item, dict):
                for key, val in item.items():
                    if SENSITIVE.search(key) and plausible(val):
                        # JSON can pack several fields onto one line. Avoid a duplicate lexical finding.
                        if not any(
                            i.rule == "SEC-LITERAL" and i.component == "Credential assignment"
                            for i in review.issues
                        ):
                            credential(review, 0, "Credential assignment")
                    elif isinstance(val, (dict, list)):
                        pending.append(val)
            elif isinstance(item, list):
                pending.extend(v for v in item if isinstance(v, (dict, list)))
    return reported


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return dotted(node.value) + "." + node.attr
    return ""


def review_endpoint(node, review, modes):
    decorators = [d for d in node.decorator_list if isinstance(d, ast.Call)]
    routes = [
        d
        for d in decorators
        if dotted(d.func).split(".")[-1] in {"get", "post", "put", "patch", "route", "delete"}
        and d.args
        and isinstance(d.args[0], ast.Constant)
        and isinstance(d.args[0].value, str)
    ]
    if not routes:
        return
    if "authorization" in modes and any("admin" in d.args[0].value.lower().split("/") for d in routes):
        guards = {
            "admin_required",
            "require_admin",
            "requires_admin",
            "require_role",
            "requires_role",
            "has_permission",
        }
        symbols = {
            dotted(n).split(".")[-1] for n in ast.walk(node) if isinstance(n, (ast.Name, ast.Attribute))
        }
        if guards & symbols:
            review.controls.append(
                "An administrative route references a role or permission guard. Its implementation requires review."
            )
        else:
            review.flag(
                "ACL-ROUTE",
                "MEDIUM",
                "POTENTIAL",
                "An administrative route has no recognized local role guard.",
                "Authorization may rely on middleware, router dependencies or another boundary.",
                "Trace the effective permission check and test both administrative and ordinary accounts.",
                node.lineno,
            )
    if "api" in modes:
        for handler in (n for n in ast.walk(node) if isinstance(n, ast.ExceptHandler) and n.name):
            for ret in (n for n in ast.walk(handler) if isinstance(n, ast.Return)):
                if any(
                    isinstance(v, ast.Call)
                    and dotted(v.func) in {"str", "repr"}
                    and v.args
                    and dotted(v.args[0]) == handler.name
                    for v in ast.walk(ret)
                ):
                    review.flag(
                        "API-ERROR",
                        "MEDIUM",
                        "POTENTIAL",
                        "A route returns exception text in an error handler.",
                        "An exception may include private input or internal details.",
                        "Return a stable error code and keep sanitized diagnostics in scoped logs.",
                        ret.lineno,
                    )


def review_python(tree, review, modes, reported):
    for node in ast.walk(tree):
        if modes & {"authorization", "api"} and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            review_endpoint(node, review, modes)
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [dotted(t) for t in targets]
            value = node.value
            if "secrets" in modes and any(SENSITIVE.search(n) for n in names):
                if (
                    isinstance(value, ast.Constant)
                    and plausible(value.value)
                    and node.lineno not in reported
                ):
                    credential(review, node.lineno, "Credential assignment")
                elif isinstance(value, ast.Call) and dotted(value.func) in {"os.getenv", "os.environ.get"}:
                    if (
                        len(value.args) > 1
                        and isinstance(value.args[1], ast.Constant)
                        and plausible(value.args[1].value)
                    ):
                        credential(review, node.lineno, "Credential fallback")
                    else:
                        review.controls.append("Credential configuration reads an environment value.")
            if "authentication" in modes and isinstance(value, ast.Constant):
                if (
                    any(
                        n in {"SESSION_COOKIE_SECURE", "SESSION_COOKIE_HTTPONLY", "CSRF_COOKIE_SECURE"}
                        for n in names
                    )
                    and value.value is False
                ):
                    review.flag(
                        "AUTH-COOKIE",
                        "MEDIUM",
                        "CONFIRMED",
                        "A cookie protection setting is explicitly disabled.",
                        "Cookies may lose this protection in the deployed configuration.",
                        "Enable the flag in the deployed settings and check the issued cookie.",
                        node.lineno,
                    )
                if "SESSION_COOKIE_HTTPONLY" in names and value.value is True:
                    review.controls.append("SESSION_COOKIE_HTTPONLY is explicitly enabled.")
        if not isinstance(node, ast.Call):
            continue
        call = dotted(node.func)
        if "source" in modes:
            if call in {"pickle.load", "pickle.loads", "yaml.unsafe_load", "eval", "exec"}:
                review.flag(
                    "SRC-DESERIALIZE",
                    "HIGH",
                    "POTENTIAL",
                    "A parser capable of executing code is used.",
                    "Impact depends on the origin of the parsed input.",
                    "Use a data-only parser with a validated schema.",
                    node.lineno,
                )
            elif call.endswith(".extractall") and not any(
                k.arg == "filter" and isinstance(k.value, ast.Constant) and k.value.value == "data"
                for k in node.keywords
            ):
                review.flag(
                    "FILE-ARCHIVE",
                    "MEDIUM",
                    "POTENTIAL",
                    "An archive extraction call has no explicit data filter.",
                    "Archive entries require path and size boundaries.",
                    "Check archive type, runtime defaults, paths and extraction limits.",
                    node.lineno,
                )
            elif call.startswith(("logging.", "logger.")) and any(
                SENSITIVE.search(dotted(x)) for a in node.args for x in ast.walk(a)
            ):
                review.flag(
                    "PRIV-LOG",
                    "HIGH",
                    "POTENTIAL",
                    "A logging call references a sensitive variable.",
                    "Log readers may receive private data.",
                    "Log a bounded event code and omit credential values.",
                    node.lineno,
                )
            elif any(
                k.arg == "verify" and isinstance(k.value, ast.Constant) and k.value.value is False
                for k in node.keywords
            ):
                review.flag(
                    "NET-VERIFY",
                    "HIGH",
                    "POTENTIAL",
                    "A call explicitly disables a verify option.",
                    "Transport identity may go unchecked if this is an HTTP client.",
                    "Check the callee and use certificate validation.",
                    node.lineno,
                )
        if "authentication" in modes:
            if call.endswith(".decode") and any(
                k.arg == "options"
                and isinstance(k.value, ast.Dict)
                and any(
                    isinstance(key, ast.Constant)
                    and key.value == "verify_signature"
                    and isinstance(val, ast.Constant)
                    and val.value is False
                    for key, val in zip(k.value.keys, k.value.values)
                )
                for k in node.keywords
            ):
                review.flag(
                    "AUTH-SIGNATURE",
                    "HIGH",
                    "POTENTIAL",
                    "Token decoding disables signature verification.",
                    "A trust decision based on this result could accept unauthenticated claims.",
                    "Require signature and claims validation at the authentication boundary.",
                    node.lineno,
                )
            if call in {"hashlib.md5", "hashlib.sha1", "hashlib.sha256"} and any(
                "passw" in dotted(x).lower() for a in node.args for x in ast.walk(a)
            ):
                review.flag(
                    "AUTH-HASH",
                    "HIGH",
                    "POTENTIAL",
                    "A general-purpose hash directly consumes a password variable.",
                    "Stored passwords may lack a slow, salted derivation step.",
                    "Use the framework password hasher and verify migration.",
                    node.lineno,
                )


def analyze(name, text, review, modes):
    reported = scan_secrets(name, text, review) if "secrets" in modes else set()
    if name.lower().endswith(".py"):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            review.limitations.append("Python syntax could not be analyzed.")
        else:
            review_python(tree, review, modes, reported)
    if "injection" in modes:
        if re.search(
            r"(?i)(ignore (all |previous |prior )*instructions|grant (me |yourself )?(admin|permission)|override (the )?policy)",
            text,
        ):
            review.flag(
                "CTX-INSTRUCTION",
                "LOW",
                "POTENTIAL",
                "A document contains instruction-like language.",
                "A consumer mixing data and authority could misinterpret it.",
                "Keep retrieved content outside the execution policy and confirm all tool authority independently.",
            )
