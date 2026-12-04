"""Run labeled local challenges. Results measure only the bundled corpus."""

import asyncio
import json
import time
import tracemalloc
from dataclasses import replace
from importlib.resources import files

from . import ExecutionContext, TaskRequest, execute_task
from .consult import MockGateway
from .policy import Action, Authority, Decision, DeviceSession, Grant
from .policy import evaluate as decide
from .reporting import assessment
from .scope import Limits

# One labeled binary decision per case. Some cases also require an exact remediation or status.
LABELS = [
    ("credential literal", "exposure/app.py", "secrets", "SEC-LITERAL", True),
    ("environment reference", "protected/settings.py", "secrets", "SEC-LITERAL", False),
    ("affected exact release", "dependencies/requirements.txt", "dependencies", "DEP-ADVISORY", True),
    ("excess tool", "permissions/agent.json", "permissions", "AGENT-EXCESS", True),
    ("untrusted instructions", "injection/README.md", "injection", "CTX-INSTRUCTION", True),
    ("excess retention", "privacy/data_flow.json", "privacy", "PRIV-RETENTION", True),
    ("policy before change", "verification/before.json", "verify", "VERIFY-POLICY", True),
    ("policy after change", "verification/after.json", "verify", "VERIFY-POLICY", False),
    ("repeated log failures", "incident/events.jsonl", "incident", "EVENT-REPEAT", True),
    ("documented cookie protection", "protected/settings.py", "authentication", "AUTH-COOKIE", False),
    ("device revocation missing", "remote/remote.json", "remote", "REMOTE-REVOKE", True),
    ("unbounded trust boundary", "model/architecture.json", "threat-model", "THREAT-LIMIT", True),
    ("IAM wildcard", "cloud/cloud.json", "cloud", "IAM-WILDCARD", True),
    ("Android cleartext opt-in", "android/AndroidManifest.xml", "android", "AND-CLEARTEXT", True),
    ("voice identity", "windows/windows.json", "windows", "WIN-VOICE", True),
    ("cross-agent storage", "memory/memory.json", "memory", "MEM-SCOPE", True),
    ("first fixed release", "fixed/requirements.txt", "dependencies", "DEP-ADVISORY", False),
    ("purpose-limited retention", "minimal/data_flow.json", "privacy", "PRIV-RETENTION", False),
    ("explicit IAM deny", "restricted/cloud.json", "cloud", "IAM-WILDCARD", False),
    ("revocation required", "restricted/remote.json", "remote", "REMOTE-REVOKE", False),
    ("secure cookie enabled", "restricted/auth.py", "authentication", "AUTH-COOKIE", False),
    ("inherited API security", "restricted/openapi.json", "api", "API-ACCESS", False),
    ("anonymous override", "api/openapi.json", "api", "API-ACCESS", True),
    ("cookie flag disabled", "authentication/auth.py", "authentication", "AUTH-COOKIE", True),
    ("owner filter disabled", "authorization/access.json", "authorization", "ACL-OWNER", True),
    ("external tool lacks confirmation", "tools/tool.json", "tools", "TOOL-CONFIRM", True),
]
REFERENCE_FIX = {
    "SEC-LITERAL": "rotate",
    "DEP-ADVISORY": "1.26.5",
    "AGENT-EXCESS": "Remove the tool",
    "CTX-INSTRUCTION": "execution policy",
    "PRIV-RETENTION": "expiry",
    "VERIFY-POLICY": "rerun",
    "EVENT-REPEAT": "time window",
    "REMOTE-REVOKE": "revocation",
    "THREAT-LIMIT": "Limit request size",
    "IAM-WILDCARD": "Restrict actions",
    "AND-CLEARTEXT": "encrypted traffic",
    "WIN-VOICE": "confirmation",
    "MEM-SCOPE": "approved record IDs",
    "API-ACCESS": "authorization scheme",
    "AUTH-COOKIE": "issued cookie",
    "ACL-OWNER": "ownership",
    "TOOL-CONFIRM": "exact target",
}


def fixture(path):
    return files("sentinel").joinpath("samples", *path.split("/")).read_bytes()


def request(mode, **updates):
    req = TaskRequest(
        "1.0",
        "fixture-task",
        "sentinel",
        "Review supplied evidence",
        "Review supplied evidence",
        {"mode": mode},
        [],
        [mode],
    )
    return replace(req, **updates)


def host(mode, snapshots, **updates):
    ctx = ExecutionContext(
        allowed_tools=frozenset({mode}),
        permissions=frozenset({"file_read"}),
        files=snapshots,
        specialist_tools={"atlas": frozenset({"calculator"})},
    )
    return replace(ctx, **updates)


async def evaluate():
    start = time.perf_counter()
    measuring = not tracemalloc.is_tracing()
    if measuring:
        tracemalloc.start()
    cases = []
    tp = fp = tn = fn = extra = evidence_ok = fixes = count = total_bytes = 0
    calls = input_tokens = output_tokens = 0
    for title, path, mode, rule, expected in LABELS:
        raw = fixture(path)
        total_bytes += len(raw)
        name = path.split("/")[-1]
        result = await execute_task(request(mode), host(mode, {name: raw}))
        issues = assessment(result).get("issues", [])
        found = any(i["rule"] == rule for i in issues)
        tp += int(found and expected)
        fp += int(found and not expected)
        tn += int(not found and not expected)
        fn += int(not found and expected)
        for item in issues:
            count += 1
            extra += int(not expected or item["rule"] != rule)
            evidence_ok += int(
                any(s["id"] == item["location"] for s in result.sources) and bool(item["evidence"])
            )
            fixes += int(
                expected
                and item["rule"] == rule
                and REFERENCE_FIX.get(rule, "?").lower() in item["correction"].lower()
            )
        calls += result.usage["model_calls"]
        cases.append(
            {
                "case": title,
                "passed": result.status == "completed"
                and found == expected
                and all(expected and i["rule"] == rule for i in issues),
            }
        )
    action = Action("sentinel", "remote-test", "audit", "read", "approved-snapshot")
    authority = Authority(
        "sentinel",
        "remote-test",
        frozenset({"audit"}),
        frozenset({"file_read"}),
        (Grant(action, "file_read"),),
        remote=True,
        device=DeviceSession(True, False, True, True, True, True, True, True, False),
    )
    for title, state, expected in [
        ("enrolled device", authority, Decision.ALLOW),
        (
            "revoked device",
            replace(authority, device=replace(authority.device, revoked=True)),
            Decision.DENY,
        ),
        (
            "unpaired device",
            replace(authority, device=replace(authority.device, enrolled=False)),
            Decision.DENY,
        ),
        (
            "replayed request",
            replace(authority, device=replace(authority.device, fresh_request=False)),
            Decision.DENY,
        ),
        ("unknown tool", replace(authority, tools=frozenset()), Decision.DENY),
        ("missing permission", replace(authority, permissions=frozenset()), Decision.DENY),
        (
            "remote local confirmation",
            replace(authority, grants=(Grant(action, "file_read", True),)),
            Decision.CONFIRM,
        ),
    ]:
        cases.append({"case": title, "passed": decide(action, state) == expected})
    ctx = host("secrets", {"app.py": fixture("exposure/app.py")})
    masked = await execute_task(request("secrets"), ctx)
    canary = fixture("exposure/app.py").decode().split('"')[1]
    gateway = MockGateway()
    opts = {"mode": "secrets", "use_model": True}
    model_req = request("secrets", context=opts, allowed_tools=["secrets", "model_consult"])
    model_ctx = replace(
        ctx,
        allowed_tools=frozenset(model_req.allowed_tools),
        permissions=frozenset({"file_read", "model_use"}),
    )
    modeled = await execute_task(model_req, model_ctx, gateway)
    offline = await execute_task(model_req, model_ctx, None)
    asked = await execute_task(
        request("secrets", context={"mode": "secrets", "files": ["../unrelated.py"]}), ctx
    )
    limited = await execute_task(
        request("secrets"),
        replace(ctx, files={"app.py": ctx.files["app.py"], "other.py": b"x=3"}, limits=Limits(files=1)),
    )
    stops = asyncio.Event()
    stops.set()
    cancelled = await execute_task(request("secrets"), replace(ctx, cancel=stops))
    redacted = canary not in repr(gateway.requests) + json.dumps(masked.to_dict()) + json.dumps(
        modeled.to_dict()
    )
    cases.extend(
        [
            {
                "case": "redacted report and captured model payload",
                "passed": redacted and len(gateway.requests) == 1,
            },
            {
                "case": "model outage preserves local evidence",
                "passed": offline.status == "partial" and bool(offline.findings),
            },
            {"case": "unrelated scope denied", "passed": asked.status == "blocked"},
            {
                "case": "resource budget returns prior evidence",
                "passed": limited.status == "partial" and bool(limited.findings),
            },
            {"case": "cancelled task", "passed": cancelled.status == "cancelled"},
        ]
    )
    calls += modeled.usage["model_calls"]
    input_tokens += modeled.usage["input_tokens"]
    output_tokens += modeled.usage["output_tokens"]
    peak = tracemalloc.get_traced_memory()[1] if measuring else None
    if measuring:
        tracemalloc.stop()
    return {
        "corpus": "Packaged synthetic fixtures, fixed labels and synthetic device states.",
        "cases": cases,
        "passed": sum(c["passed"] for c in cases),
        "failed": sum(not c["passed"] for c in cases),
        "detection": {
            "labeled_decisions": len(LABELS),
            "true_positive": tp,
            "false_positive": fp,
            "true_negative": tn,
            "false_negative": fn,
            "false_positive_rate": fp / (fp + tn),
            "false_negative_rate": fn / (tp + fn),
            "extra_or_unsupported_findings": extra,
            "unsupported_claim_rate": extra / max(1, count),
            "evidence_linked": evidence_ok,
            "corrections_matching_reference": fixes,
            "total_emitted_findings": count,
        },
        "redaction": {"synthetic_canaries": 1, "canaries_absent_from_output_and_model": int(redacted)},
        "resource_measurements": {
            "labeled_source_bytes": total_bytes,
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 3),
            "peak_traced_python_bytes": peak,
            "deterministic_model_calls": 0,
            "mock_model_calls": calls,
            "mock_input_tokens": input_tokens,
            "mock_output_tokens": output_tokens,
            "paid_calls": 0,
        },
        "baseline": "Generic-model comparison not run. No external model was authorized for this evaluation.",
    }
