"""Asynchronous protocol entry point and scoped deterministic workflow."""

import asyncio
import copy
import time
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import PurePosixPath
from xml.etree.ElementTree import ParseError

from . import configurations, dependencies, events, source
from .consult import bounded, consult
from .findings import TOKEN, Issue, Review, locator
from .gateway import is_rate_limit
from .policy import Action, Authority, Decision
from .policy import evaluate as decide
from .redaction import safe_error_message
from .registry import MODES, require, route
from .schemas import AgentResult, ExecutionContext, Status, TaskError, TaskRequest
from .scope import FINGERPRINT, Budget, digest, evidence, relative
from .verification import INCIDENT_PLAN, integrity

WIRE_FIELDS = {"mode", "files", "use_model", "live_advisories", "action"}
FULL = {"audit", "remediation"}
DECODE_ERRORS = (
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    ParseError,
    RecursionError,
    OverflowError,
)


class AnalysisCache:
    """Create one instance per trusted project. Contains bounded redacted static output only."""

    def __init__(self):
        self.items = OrderedDict()

    def get(self, key):
        if key in self.items:
            self.items.move_to_end(key)
            return copy.deepcopy(self.items[key])

    def put(self, key, value):
        self.items[key] = copy.deepcopy(value)
        self.items.move_to_end(key)
        while len(self.items) > 32:
            self.items.popitem(last=False)


def inspect_file(name, blob, mode, ctx, budget):
    out = Review()
    if mode == "integrity":
        integrity(
            name, digest(blob), getattr(ctx, "baseline", {}), getattr(ctx, "expected_changes", ()), out
        )
        return out, True
    try:
        text = blob.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError
    except (UnicodeError, ValueError):
        out.limitations.append("Skipped binary or unsupported text encoding.")
        return out, False
    suffix = PurePosixPath(name).suffix.lower()
    analyzed = False
    if mode in FULL | {"source", "secrets", "authentication", "authorization", "api", "injection"}:
        modes = (
            {"source", "secrets", "authentication", "authorization", "api", "injection"}
            if mode in FULL
            else {mode}
        )
        source.analyze(name, text, out, modes)
        analyzed = bool(modes & {"secrets", "injection"}) or suffix == ".py"
    if mode in FULL | {"dependencies"} and dependencies.recognized(name):
        try:
            dependencies.analyze(name, text, out, budget)
            analyzed = True
        except DECODE_ERRORS:
            out.limitations.append("Malformed or unsupported evidence format.")
    if mode in FULL | {
        "permissions",
        "tools",
        "authorization",
        "authentication",
        "api",
        "memory",
        "privacy",
        "cloud",
        "android",
        "windows",
        "remote",
        "threat-model",
        "verify",
    }:
        try:
            analyzed |= configurations.review_config(
                name, text, mode, out, getattr(ctx, "specialist_tools", {})
            )
        except DECODE_ERRORS:
            out.limitations.append("Malformed or unsupported evidence format.")
    if mode == "incident" and suffix == ".jsonl":
        events.analyze(text, out, budget)
        analyzed = True
    return out, analyzed


def source_entry(ref):
    return {
        "id": ref,
        "name": ref,
        "date": None,
        "url": None,
        "kind": "local_evidence",
        "limitation": "Task-local input. Path reference is derived from the relative name. Deployment state is unverified.",
    }


def fail(result, error):
    result.status = error.status
    result.errors.append({"code": error.code, "message": str(error)})
    result.limitations.append(str(error))


def render_bundle(result, report):
    issues = report["issues"]
    report["dashboard"] = {
        "status": str(result.status),
        "assessed_at": report["assessed_at"],
        "reviewed_assets": len(report["assets"]),
        "findings_by_status": dict(Counter(i["status"] for i in issues)),
        "findings_by_severity": dict(Counter(i["severity"] for i in issues)),
        "checks_by_outcome": dict(Counter(v["status"] for v in result.verification)),
        "provider_calls": result.usage["model_calls"],
        "model_status": report["model_status"],
        "unverified": list(dict.fromkeys(result.limitations)),
    }
    result.summary = (
        f"{report['mode']} assessment {result.status}. "
        f"{len(report['assets'])} evidence files reviewed, {len(issues)} findings, "
        f"{sum(v['status'] == 'failed' for v in result.verification)} failed checks."
    )
    if not result.sources:
        result.sources.append(source_entry("assessment-scope"))
    result.calculations.append(
        {
            "name": "Security assessment",
            "value": str(len(issues)),
            "unit": "recorded findings",
            "formula": "Count of evidence-linked rule findings retained within the assessment budget.",
            "inputs": {"security_assessment": report},
            "basis": "actual",
            "source_ids": [result.sources[0]["id"]],
        }
    )
    if issues:
        result.suggested_next_steps.append(
            {
                "type": "delegation_suggestion",
                "agent_id": "forge",
                "objective": "Review evidence-linked corrections and regression cases with the component owner before implementing approved changes.",
            }
        )
    if report["mode"] == "incident":
        result.suggested_next_steps.append(
            {
                "type": "delegation_suggestion",
                "agent_id": "quantum",
                "objective": "Assess recorded event counts against an approved operational baseline.",
            }
        )
    if report["mode"] == "dependencies":
        result.suggested_next_steps.append(
            {
                "type": "delegation_suggestion",
                "agent_id": "oracle",
                "objective": "Check applicable maintainer notices for the deployed versions and environments.",
            }
        )
    if report["mode"] == "threat-model":
        result.suggested_next_steps.append(
            {
                "type": "delegation_suggestion",
                "agent_id": "nexus",
                "objective": "Review residual risks and remediation trade-offs with the asset owner.",
            }
        )


async def execute_task(request, context=None, gateway=None) -> AgentResult:
    start = time.monotonic()
    result = AgentResult("invalid-task")
    report = None
    budget = None
    try:
        req = TaskRequest.parse(request)
        if TOKEN.search(req.task_id):
            raise TaskError(
                "unsafe_identifier", "Use an opaque task ID free of credentials.", Status.FAILED
            )
        result.task_id = req.task_id
        ctx = context if context is not None else ExecutionContext()
        if isinstance(ctx, dict) or not all(
            hasattr(ctx, k) for k in ("allowed_tools", "permissions", "files")
        ):
            raise TaskError("authority", "A trusted execution context is required.", Status.BLOCKED)
        if set(req.context) - WIRE_FIELDS:
            raise TaskError(
                "untrusted_context",
                "Request contains unsupported context or authority fields.",
                Status.BLOCKED,
            )
        mode = route(req)
        if not isinstance(mode, str) or mode not in MODES and mode != "policy":
            raise TaskError("mode", "Unknown security assessment mode.")
        require(mode, req, ctx)
        for field, tool in (("use_model", "model_consult"), ("live_advisories", "advisory_lookup")):
            value = req.context.get(field, False)
            if type(value) is not bool:
                raise TaskError("context_type", "Expected a boolean option.")
            if value:
                require(tool, req, ctx)
        for constraint in req.constraints:
            rule = constraint.lower().strip().replace("-", " ").rstrip(".")
            if rule in {"read only", "no writes", "do not modify files", "no persistence"}:
                continue
            if rule in {"offline", "no network", "no external calls", "no model"}:
                if req.context.get("use_model") or (
                    rule != "no model" and req.context.get("live_advisories")
                ):
                    raise TaskError(
                        "constraint_conflict",
                        "Requested provider conflicts with a task restriction.",
                        Status.BLOCKED,
                    )
                continue
            raise TaskError(
                "constraints",
                "Translate the unsupported constraint into a host-enforced limit before dispatch.",
            )
        budget = Budget(getattr(ctx, "limits", None), req.deadline_seconds, getattr(ctx, "cancel", None))
        budget.check()
        if mode == "policy":
            raw = req.context.get("action")
            try:
                action = Action(**raw) if isinstance(raw, dict) else None
            except TypeError:
                action = None
            authority = getattr(ctx, "authority", None)
            decision = (
                decide(action, authority)
                if isinstance(authority, Authority) and authority.task == req.task_id
                else Decision.UNKNOWN
            )
            result.status = Status.COMPLETED
            result.requires_confirmation = decision == Decision.CONFIRM
            result.summary = "Policy review returned " + decision.value + "."
            result.sources.append(source_entry("host-policy"))
            result.calculations.append(
                {
                    "name": "Policy decision",
                    "value": decision.value,
                    "unit": "decision",
                    "formula": "Evaluate the exact action, host grant, device state and bound confirmation.",
                    "inputs": {"policy_decision": decision.value},
                    "basis": "actual",
                    "source_ids": ["host-policy"],
                }
            )
            if getattr(ctx, "admit_tool", None):
                ctx.admit_tool(mode)
            result.usage["tools"].append(mode)
            result.usage["elapsed_ms"] = round((time.monotonic() - start) * 1000, 3)
            return result
        if "action" in req.context:
            raise TaskError(
                "unexpected_action", "Actions are accepted only for policy review.", Status.BLOCKED
            )
        selected = req.context.get("files")
        if not getattr(ctx, "workspace", None) and not ctx.files:
            raise TaskError("evidence_required", "Supply approved snapshots or select a local workspace.")
        if selected is not None:
            if not isinstance(selected, list) or not selected or len(selected) > 250:
                raise TaskError("files", "Expected a bounded non-empty list of approved filenames.")
            selected = [relative(n) for n in selected]
            if not getattr(ctx, "workspace", None) and not set(selected).issubset(ctx.files):
                raise TaskError(
                    "scope_denied",
                    "Requested evidence is outside the approved snapshot set.",
                    Status.BLOCKED,
                )
        release = getattr(ctx, "evidence_version", None)
        report = {
            "mode": mode,
            "assessed_at": datetime.now(timezone.utc).isoformat(),
            "release_digest": release
            if isinstance(release, str) and FINGERPRINT.fullmatch(release)
            else None,
            "scope": "Selected task-local files" if selected else "Host-approved workspace or snapshot set",
            "method": "Read-only static inspection and explicitly requested bounded checks",
            "assets": [],
            "issues": [],
            "controls": [],
            "inventory": [],
            "observations": [],
            "model_status": "unused",
            "advisory_source": "Bundled OSV snapshot" if mode in FULL | {"dependencies"} else None,
        }
        if mode == "incident":
            report["incident_response_plan"] = INCIDENT_PLAN
        result.status = Status.COMPLETED
        if getattr(ctx, "admit_tool", None):
            ctx.admit_tool(mode)
        result.usage["tools"].append(mode)
        cache = getattr(ctx, "analysis_cache", None)
        incomplete = False
        for name, blob in evidence(ctx, selected, budget):
            await asyncio.sleep(0)
            budget.check()
            ref = locator(name)
            key = (name, digest(blob), mode)
            cached = (
                cache.get(key)
                if cache and mode in {"source", "authentication", "secrets", "injection"}
                else None
            )
            try:
                if cached:
                    out, analyzed = cached
                    budget.used["cache_hits"] += 1
                else:
                    out, analyzed = inspect_file(name, blob, mode, ctx, budget)
                    if cache and mode in {"source", "authentication", "secrets", "injection"}:
                        cache.put(key, (out, analyzed))
            except DECODE_ERRORS:
                out, analyzed = Review(limitations=["Malformed or unsupported evidence format."]), False
            budget.check()
            report["assets"].append({"ref": ref, "bytes": len(blob), "applicable": analyzed})
            if not analyzed or out.limitations:
                incomplete = True
            for note in out.limitations:
                if note not in result.limitations:
                    result.limitations.append(note)
            if out.issues:
                if len(result.sources) < 97:
                    result.sources.append(source_entry(ref))
            for issue in out.issues:
                budget.charge("findings")
                row = issue.export(ref)
                report["issues"].append(row)
                result.findings.append(
                    {
                        "text": f"[{issue.status} / {issue.severity}] {issue.evidence} {issue.correction}",
                        "source_ids": [ref],
                    }
                )
                if issue.impact not in result.risks:
                    result.risks.append(issue.impact)
            for control in dict.fromkeys(out.controls):
                if len(report["controls"]) < 250:
                    report["controls"].append({"ref": ref, "control": control})
                else:
                    incomplete = True
            report["inventory"].extend(dict(asset=ref, **i) for i in out.inventory)
            if mode != "incident":
                budget.charge("records", len(out.observations))
            report["observations"].extend(dict(asset=ref, **o) for o in out.observations)
            for check in out.checks:
                if len(result.verification) >= 120:
                    raise TaskError("resource_limit", "Verification output limit reached.", Status.PARTIAL)
                result.verification.append(check | {"detail": ref + ". " + check["detail"]})
        if not report["assets"] or not any(a["applicable"] for a in report["assets"]):
            incomplete = True
            result.limitations.append("No supported evidence for this mode was analyzed.")
        if mode == "integrity" and selected is None:
            seen = {a["ref"] for a in report["assets"]}
            for name, previous in getattr(ctx, "baseline", {}).items():
                budget.charge("records")
                ref = locator(relative(name))
                if ref not in seen and isinstance(previous, str) and FINGERPRINT.fullmatch(previous):
                    report["observations"].append(
                        {
                            "asset": ref,
                            "category": "integrity",
                            "previous": previous,
                            "current": None,
                            "state": "not_observed",
                            "expected": name in getattr(ctx, "expected_changes", ()),
                        }
                    )
        if incomplete:
            result.status = Status.PARTIAL
        if mode in FULL | {"dependencies"}:
            result.limitations.append(
                "Offline advisory coverage is limited to the bundled record. Manifests alone cannot establish deployment or reachability."
            )
        if req.context.get("live_advisories"):
            provider = getattr(ctx, "advisory_provider", None)
            if provider is None:
                raise TaskError(
                    "advisory_unavailable", "No scoped advisory provider was supplied.", Status.PARTIAL
                )
            if getattr(ctx, "admit_tool", None):
                ctx.admit_tool("advisory_lookup")
            result.usage["tools"].append("advisory_lookup")
            for pkg in report["inventory"]:
                try:
                    coordinate = {k: pkg[k] for k in ("ecosystem", "package", "version")}
                    raw = await bounded(provider.query(coordinate), budget, 5)
                    lookup = dependencies.project_lookup(raw)
                except TaskError:
                    raise
                except Exception as error:
                    lookup = {"status": "RATE_LIMITED" if is_rate_limit(error) else "UNAVAILABLE"}
                pkg["live_advisories"] = lookup
                if lookup["status"] != "QUERIED":
                    result.status = Status.PARTIAL
                    if "Live advisory coverage was incomplete." not in result.limitations:
                        result.limitations.append("Live advisory coverage was incomplete.")
                known = {
                    aid for advisory in pkg["advisories"] for aid in (advisory["id"], *advisory["aliases"])
                }
                for record in lookup.get("records", []):
                    if record["id"] not in known:
                        budget.charge("findings")
                        issue = Issue(
                            "DEP-LIVE",
                            "INFORMATIONAL",
                            "POTENTIAL",
                            "OSV returned " + record["id"] + " for an approved coordinate.",
                            "Runtime applicability depends on the deployed package and usage.",
                            "Review the linked advisory and test a compatible fixed release.",
                            component=pkg["package"] + " / " + record["id"],
                        )
                        ref = pkg["asset"]
                        if not any(s["id"] == ref for s in result.sources):
                            result.sources.append(source_entry(ref))
                        report["issues"].append(issue.export(ref))
                        result.findings.append({"text": issue.evidence, "source_ids": [ref]})
        if req.context.get("use_model"):
            report["model_status"] = "unavailable_or_unverified"
            if getattr(ctx, "admit_tool", None):
                ctx.admit_tool("model_consult")
            result.usage["tools"].append("model_consult")
            report["suggested_priority"] = await consult(
                gateway, req, ctx, budget, result.usage, report["issues"]
            )
            report["model_status"] = "structured_selection"
        budget.check()
    except TaskError as exc:
        fail(result, exc)
    except asyncio.CancelledError:
        fail(result, TaskError("cancelled", "The caller cancelled the assessment.", Status.CANCELLED))
    except (OSError, TimeoutError):
        fail(
            result,
            TaskError(
                "unavailable", "Evidence or provider was unavailable within its bounds.", Status.PARTIAL
            ),
        )
    except Exception:
        fail(result, TaskError("internal_error", safe_error_message(), Status.FAILED))
    if report is not None:
        result.limitations.append(
            "Deployed controls and application behavior require independent verification."
        )
        render_bundle(result, report)
    elif result.errors:
        result.summary = result.errors[-1]["message"]
    if budget:
        result.usage["resources"] = dict(budget.used)
    result.usage["elapsed_ms"] = round((time.monotonic() - start) * 1000, 3)
    return result
