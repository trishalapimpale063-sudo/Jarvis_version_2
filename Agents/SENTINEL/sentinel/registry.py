"""Read-only local tool contracts. A composite audit is an explicitly granted capability."""

from dataclasses import dataclass

from .schemas import Status, TaskError

MODES = {
    "audit": "Review supported local code, configuration, declared dependencies and credential indicators.",
    "source": "Inspect Python syntax and supported file-handling and logging patterns.",
    "dependencies": "Inventory supported manifests and compare exact release pins with the offline snapshot.",
    "secrets": "Identify likely credential exposures without exporting matched values.",
    "authentication": "Review Python session/token settings and declared authentication controls.",
    "authorization": "Review declared access controls and resource ownership.",
    "permissions": "Compare specialist manifests with the trusted host tool baseline.",
    "tools": "Assess declared safeguards and side effects of a proposed tool.",
    "injection": "Review untrusted local text for instruction-like language.",
    "privacy": "Review declared data flows, consent, retention and deletion.",
    "memory": "Review declared cross-agent memory boundaries and retention safeguards.",
    "windows": "Check documented Windows desktop automation controls.",
    "android": "Inspect Android manifest transport settings, permissions and metadata.",
    "remote": "Review declared paired-device and desktop task controls.",
    "cloud": "Inspect IAM statements, Firestore rules and declared cloud controls.",
    "api": "Review effective OpenAPI security requirements.",
    "threat-model": "Map declared trust boundaries and missing controls to STRIDE concerns.",
    "incident": "Assess bounded JSON Lines events and propose a response plan.",
    "integrity": "Compare selected content hashes to an approved host baseline.",
    "remediation": "Build evidence-linked local remediation proposals.",
    "verify": "Evaluate a supplied access policy against fixed positive and negative cases.",
}


@dataclass(frozen=True)
class Tool:
    name: str
    purpose: str
    permission: str

    def describe(self):
        if self.name == "policy":
            inputs = {
                "type": "object",
                "required": ["mode", "action"],
                "additionalProperties": False,
                "properties": {
                    "mode": {"const": "policy"},
                    "action": {
                        "type": "object",
                        "required": ["agent", "task", "tool", "operation", "resource"],
                        "additionalProperties": False,
                        "properties": {
                            k: {"type": "string"}
                            for k in ("agent", "task", "tool", "operation", "resource", "argument_sha256")
                        },
                    },
                },
            }
        elif self.name in {"model_consult", "advisory_lookup"}:
            inputs = {
                "type": "object",
                "properties": {
                    "use_model" if self.name == "model_consult" else "live_advisories": {"const": True}
                },
            }
        else:
            inputs = {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "mode": {"const": self.name},
                    "files": {"type": "array", "minItems": 1, "maxItems": 250, "items": {"type": "string"}},
                    "use_model": {"type": "boolean"},
                    "live_advisories": {"type": "boolean"},
                },
            }
        return {
            "name": self.name,
            "description": self.purpose,
            "required_permissions": [self.permission],
            "authorized_scope": "Only approved evidence for this task.",
            "input_schema": inputs,
            "output_schema": {
                "type": "object",
                "required": ["findings", "calculations", "verification", "sources"],
            },
            "side_effect": "authorized provider request"
            if self.name in {"model_consult", "advisory_lookup"}
            else "read_only",
            "resource_limits": {"max_files": 250, "max_bytes": 8000000, "max_findings": 96},
            "timeout": "Task deadline; provider requests additionally have a transport timeout.",
            "cancellation": "Between bounded work units and while awaiting a provider.",
            "failure_handling": "Return a structured status and preserve verified evidence.",
            "verification": "See tests and scenario results in reports/EVALUATION_RESULTS.md.",
        }


REGISTRY = {m: Tool(m, d, "file_read") for m, d in MODES.items()}
REGISTRY.update(
    model_consult=Tool("model_consult", "Prioritize deterministic remediation categories.", "model_use"),
    advisory_lookup=Tool(
        "advisory_lookup", "Query explicitly approved public package coordinates.", "advisory_lookup"
    ),
)
REGISTRY["policy"] = Tool(
    "policy", "Evaluate a proposed action against the task's trusted authority.", "policy_review"
)


def require(name, req, ctx):
    tool = REGISTRY.get(name)
    if (
        not tool
        or name not in req.allowed_tools
        or name not in ctx.allowed_tools
        or tool.permission not in ctx.permissions
    ):
        raise TaskError(
            "permission_denied", "The trusted host and task must authorize this capability.", Status.BLOCKED
        )


def route(req):
    if "mode" in req.context:
        return req.context["mode"]
    names = req.context.get("files")
    # Infer the objective from the evidence type as well as the requested intent.
    if isinstance(names, list) and len(names) == 1 and isinstance(names[0], str):
        from .dependencies import recognized

        if recognized(names[0]):
            return "dependencies"
        if names[0].lower().endswith(".jsonl"):
            return "incident"
    q = (req.objective + " " + req.query).lower()
    for mode, phrases in [
        ("integrity", ("what changed", "content hash", "baseline comparison")),
        ("verify", ("did the fix", "check the correction", "regression", "verify")),
        ("privacy", ("how long", "personal data", "retain", "retention", "privacy")),
        ("permissions", ("what can this agent", "least privilege", "permissions")),
        ("dependencies", ("installed packages", "outdated libraries", "dependenc")),
        ("incident", ("failed sign", "incident", "security log")),
        ("threat-model", ("trust boundar", "threat model")),
        ("authentication", ("logging in", "password reset", "authentication")),
        ("secrets", ("credential", "secret")),
        ("remediation", ("remediat", "prioritize fixes")),
    ]:
        if any(p in q for p in phrases):
            return mode
    return "audit"
