"""Metadata-only assessments. JSON pointers identify the original evidence locally."""

import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

from .policy import AGENTS
from .schemas import strict_json

# Each row describes an explicit control failure, its consequence and the smallest change.
CONTROLS = {
    "authentication": {
        "passwords_plaintext": (
            True,
            "AUTH-STORAGE",
            "HIGH",
            "Stored passwords are readable.",
            "Use a salted adaptive password hasher.",
        ),
        "validate_token_signature": (
            False,
            "AUTH-TOKEN",
            "HIGH",
            "Unauthenticated claims may be trusted.",
            "Verify the issuer, signature, audience and expiry.",
        ),
        "reset_token_expires": (
            False,
            "AUTH-RESET",
            "MEDIUM",
            "An old reset token may remain usable.",
            "Expire and invalidate reset tokens after use.",
        ),
        "oauth_state_validated": (
            False,
            "AUTH-OAUTH",
            "MEDIUM",
            "The callback may be detached from the initiating session.",
            "Bind a fresh state value to the session.",
        ),
        "admin_mfa": (
            False,
            "AUTH-ADMIN",
            "MEDIUM",
            "Privileged accounts depend on one factor.",
            "Require a second factor for administrative access.",
        ),
    },
    "authorization": {
        "ownership_checked": (
            False,
            "ACL-OWNER",
            "HIGH",
            "One account may receive another account's resource.",
            "Check resource ownership at the server boundary.",
        ),
        "default_allow": (
            True,
            "ACL-DEFAULT",
            "HIGH",
            "Unlisted operations may be permitted.",
            "Deny operations without an explicit grant.",
        ),
        "admin_requires_role": (
            False,
            "ACL-ADMIN",
            "HIGH",
            "Administrative actions lack the declared role gate.",
            "Require an administrator role for each protected action.",
        ),
    },
    "windows": {
        "voice_is_identity": (
            True,
            "WIN-VOICE",
            "HIGH",
            "Consequential commands may rely only on voice input.",
            "Require a verified local session and action-specific confirmation.",
        ),
        "signed_plugins_required": (
            False,
            "WIN-PLUGIN",
            "MEDIUM",
            "Unreviewed plugins may receive desktop capabilities.",
            "Restrict plugin loading to reviewed releases.",
        ),
        "unrestricted_filesystem": (
            True,
            "WIN-FILES",
            "HIGH",
            "Automation can read unrelated user files.",
            "Bind file access to selected project roots.",
        ),
        "confirm_external_actions": (
            False,
            "WIN-CONFIRM",
            "HIGH",
            "Messages or other external changes may be sent without review.",
            "Confirm the recipient and final action locally.",
        ),
    },
    "android": {
        "background_visible": (
            False,
            "AND-BACKGROUND",
            "MEDIUM",
            "Users may be unaware of background collection.",
            "Display active collection and a stop control.",
        ),
        "embedded_provider_key": (
            True,
            "AND-KEY",
            "HIGH",
            "An application-distributed key may be reusable.",
            "Keep provider credentials on a protected backend.",
        ),
        "credential_storage_protected": (
            False,
            "AND-STORAGE",
            "HIGH",
            "App credentials may be readable at rest.",
            "Protect device-bound keys with Android Keystore.",
        ),
    },
    "remote": {
        "device_enrollment": (
            False,
            "REMOTE-ENROLL",
            "HIGH",
            "An unpaired device may submit requests.",
            "Bind every session to an enrolled device.",
        ),
        "revocation_checked": (
            False,
            "REMOTE-REVOKE",
            "HIGH",
            "A deauthorized device may retain access.",
            "Recheck revocation when authorizing each task.",
        ),
        "replay_checked": (
            False,
            "REMOTE-REPLAY",
            "HIGH",
            "An accepted action could run repeatedly.",
            "Atomically reserve a unique authenticated request ID.",
        ),
        "desktop_confirmation": (
            False,
            "REMOTE-CONFIRM",
            "HIGH",
            "Remote requests may skip the desktop gate.",
            "Bind confirmation to the exact operation and arguments.",
        ),
        "encrypted": (
            False,
            "REMOTE-TLS",
            "HIGH",
            "Transport may expose private task data.",
            "Authenticate both endpoints over encrypted transport.",
        ),
        "session_expiration": (
            False,
            "REMOTE-EXPIRY",
            "HIGH",
            "Old sessions may retain authority.",
            "Enforce session expiry at dispatch.",
        ),
        "result_integrity": (
            False,
            "REMOTE-RESULT",
            "MEDIUM",
            "Results may lose their binding to the originating task.",
            "Authenticate the result, task ID and device identity.",
        ),
    },
    "memory": {
        "cross_agent_read": (
            True,
            "MEM-SCOPE",
            "HIGH",
            "One specialist may read unrelated private context.",
            "Bind each read to its owner, task and approved record IDs.",
        ),
        "approved_persistence": (
            False,
            "MEM-CONSENT",
            "MEDIUM",
            "Private context may be retained unexpectedly.",
            "Require explicit retention consent.",
        ),
        "retrieval_trusted": (
            True,
            "MEM-TRUST",
            "HIGH",
            "Stored instructions may acquire tool privileges.",
            "Treat every retrieved record as data.",
        ),
        "sensitive_filtering": (
            False,
            "MEM-FILTER",
            "HIGH",
            "Memory may contain reusable secrets.",
            "Persist a typed summary with a strict field allowlist.",
        ),
        "deletion_supported": (
            False,
            "MEM-DELETE",
            "MEDIUM",
            "Stored personal context may outlive its purpose.",
            "Implement deletion and finite retention.",
        ),
    },
    "cloud": {
        "public_read": (
            True,
            "CLOUD-PUBLIC",
            "MEDIUM",
            "Stored data may be accessible anonymously.",
            "Limit public access to assets explicitly intended for publication.",
        ),
        "admin_service_account": (
            True,
            "CLOUD-ADMIN",
            "HIGH",
            "Routine workloads may have administrative access.",
            "Scope the workload identity to required resources.",
        ),
        "sensitive_logging": (
            True,
            "CLOUD-LOG",
            "HIGH",
            "Logs may duplicate sensitive records.",
            "Remove private fields before writing logs.",
        ),
    },
}

ALIASES = {
    "manifest": "permissions",
    "agent": "permissions",
    "data-flow": "privacy",
    "architecture": "threat-model",
    "flows": "privacy",
    "verification": "verify",
    "policy": "verify",
    "tool": "tools",
}


def control_review(kind, doc, out):
    seen = 0
    for key, (bad, rule, severity, impact, fix) in CONTROLS[kind].items():
        if key not in doc:
            continue
        seen += 1
        if type(doc[key]) is not bool:
            raise ValueError("Control must be boolean.")
        if doc[key] is bad:
            out.flag(
                rule,
                severity,
                "CONFIRMED",
                f"/{key} is explicitly {str(bad).lower()} in the supplied description.",
                impact,
                fix,
                component="/" + key,
            )
        else:
            out.controls.append(f"/{key} declares the protective setting.")
    if not seen:
        out.limitations.append("No recognized control fields in the supplied description.")


def rows(doc, key):
    items = doc.get(key)
    if not isinstance(items, list) or len(items) > 500 or not all(isinstance(x, dict) for x in items):
        raise ValueError("Expected a bounded object list.")
    return items


def privacy(doc, out):
    for i, flow in enumerate(rows(doc, "flows")):
        ref = f"/flows/{i}"
        for field in ("retention_days", "required_days"):
            if flow.get(field) is not None and (type(flow[field]) is not int or flow[field] < 0):
                raise ValueError("Invalid retention.")
        days, need = flow.get("retention_days"), flow.get("required_days")
        if flow.get("retention") == "indefinite" or days is not None and need is not None and days > need:
            out.flag(
                "PRIV-RETENTION",
                "MEDIUM",
                "CONFIRMED",
                "Retention is indefinite or exceeds the documented need.",
                "Private records can remain available beyond their purpose.",
                "Set a purpose-based expiry and verify deletion on representative records.",
                component=ref,
            )
        for field, code, correction in [
            ("necessary", "PRIV-MINIMIZE", "Remove unnecessary collection."),
            ("consent", "PRIV-CONSENT", "Document the user's choice before optional collection."),
            ("deletion", "PRIV-DELETE", "Provide deletion of approved records and verify its scope."),
            ("export", "PRIV-EXPORT", "Provide an authenticated export for approved data."),
        ]:
            if flow.get(field) is False:
                out.flag(
                    code,
                    "MEDIUM",
                    "POTENTIAL",
                    f"{ref}/{field} is false.",
                    "People may have limited control over their data.",
                    correction,
                    component=ref,
                )
        missing = [k for k in ("purpose", "storage", "access", "external_sharing") if k not in flow]
        if missing:
            out.limitations.append("A flow lacks a documented purpose, storage, access or sharing field.")


def tool_metadata(tool, out, pointer):
    effect = tool.get("side_effect")
    if effect not in {"read_only", "local_reversible", "external", "high_impact"}:
        out.limitations.append("A tool lacks a recognized consequence classification.")
    for key in (
        "input_validation",
        "output_validation",
        "timeout",
        "cancellation",
        "permission_gate",
        "error_handling",
        "verification",
        "resource_scope",
        "data_filter",
        "network_scope",
    ):
        if tool.get(key) is False:
            out.flag(
                "TOOL-CONTROL",
                "MEDIUM",
                "CONFIRMED",
                f"A tool declares {key} disabled.",
                "Tool behavior may exceed the caller's intended scope.",
                f"Enforce {key} in the trusted dispatcher.",
                component=f"{pointer}/{key}",
            )
        elif key not in tool:
            out.limitations.append("One or more tool safeguards are undocumented.")
    if effect in {"external", "high_impact"} and tool.get("confirmation") is not True:
        out.flag(
            "TOOL-CONFIRM",
            "HIGH",
            "POTENTIAL",
            "A consequential tool lacks a declared confirmation gate.",
            "An external action may occur without approval.",
            "Bind confirmation to the exact target and arguments.",
            component=pointer,
        )


def manifests(doc, out, policies):
    identity = doc.get("agent_id")
    requested = doc.get("available_tools", doc.get("tools", []))
    if not isinstance(identity, str) or not isinstance(requested, list) or len(requested) > 250:
        raise ValueError("Invalid manifest.")
    if identity not in AGENTS:
        out.flag(
            "AGENT-UNKNOWN",
            "HIGH",
            "CONFIRMED",
            "Agent ID is outside the registered specialist set.",
            "The caller has no established specialist identity.",
            "Reject dispatch until identity and registration are verified.",
        )
    if identity not in policies:
        out.limitations.append("No host-approved tool baseline for this specialist.")
    for i, spec in enumerate(requested):
        name = spec.get("name") if isinstance(spec, dict) else spec
        if not isinstance(name, str):
            raise ValueError("Invalid tool name.")
        if identity in policies and name not in policies[identity]:
            out.flag(
                "AGENT-EXCESS",
                "HIGH",
                "CONFIRMED",
                "Requested tool is absent from the host-supplied allowlist.",
                "Granting this request would expand the specialist's authority.",
                "Remove the tool from this specialist's requested set.",
                component=f"/available_tools/{i}",
            )
        elif identity not in policies and name in {
            "shell",
            "admin",
            "send_email",
            "send_message",
            "make_payment",
            "publish",
        }:
            out.flag(
                "AGENT-REVIEW",
                "MEDIUM",
                "POTENTIAL",
                "The manifest requests a consequential capability without an approved baseline.",
                "An unnecessary grant may give the specialist external side effects.",
                "Verify task need, remove unused tools and require an independent gate.",
                component=f"/available_tools/{i}",
            )
        if isinstance(spec, dict):
            tool_metadata(spec, out, f"/available_tools/{i}")


def threat(doc, out):
    for i, edge in enumerate(rows(doc, "boundaries")):
        ref = f"/boundaries/{i}"
        for key, stride, rule, impact, fix in (
            (
                "authenticated",
                "Spoofing",
                "THREAT-IDENTITY",
                "Origin identity may be ambiguous.",
                "Authenticate the communicating principal.",
            ),
            (
                "integrity",
                "Tampering",
                "THREAT-INTEGRITY",
                "Transferred data may be altered.",
                "Bind the payload to its authenticated source.",
            ),
            (
                "audited",
                "Repudiation",
                "THREAT-AUDIT",
                "Accountability for operations may be incomplete.",
                "Record scoped event IDs and outcomes.",
            ),
            (
                "encrypted",
                "Information disclosure",
                "THREAT-PRIVACY",
                "Private data may cross the boundary in clear text.",
                "Encrypt and minimize data in transit.",
            ),
            (
                "bounded",
                "Denial of service",
                "THREAT-LIMIT",
                "Unbounded work may exhaust processing capacity.",
                "Limit request size and processing time.",
            ),
            (
                "authorized",
                "Elevation of privilege",
                "THREAT-AUTHORITY",
                "An operation may lack an independent grant.",
                "Check exact permissions at dispatch.",
            ),
        ):
            if edge.get(key) is False:
                out.flag(
                    rule,
                    "MEDIUM",
                    "POTENTIAL",
                    f"{stride}: {ref}/{key} is false in the architecture description.",
                    impact,
                    fix,
                    component=ref,
                )
            elif edge.get(key) is True:
                out.controls.append(f"{ref}/{key} is documented.")
        if "asset" not in edge or "from" not in edge or "to" not in edge:
            out.limitations.append("A trust boundary lacks an asset or endpoint description.")


def openapi(doc, out):
    count = 0
    for path, route in doc.get("paths", {}).items():
        for verb, op in route.items():
            if verb not in {"get", "post", "put", "patch", "delete", "options", "head", "trace"}:
                continue
            count += 1
            req = op.get("security", doc.get("security"))
            if req is None or req == [] or isinstance(req, list) and {} in req:
                out.flag(
                    "API-ACCESS",
                    "MEDIUM",
                    "POTENTIAL",
                    "An API operation allows or does not document anonymous access.",
                    "Private resources could be exposed if runtime controls are also absent.",
                    "Confirm intended public scope or require an authorization scheme.",
                    component=f"operation/{count}",
                )
            else:
                out.controls.append("An API operation declares a security requirement.")
            for code, response in op.get("responses", {}).items():
                if not str(code).startswith("2") or not isinstance(response, dict):
                    continue
                schema = (
                    response.get("content", {})
                    .get("application/json", {})
                    .get("schema", response.get("schema", {}))
                )
                for field, spec in schema.get("properties", {}).items():
                    if field.lower() in {
                        "password",
                        "password_hash",
                        "private_key",
                        "client_secret",
                    } and not spec.get("writeOnly"):
                        out.flag(
                            "API-RESPONSE",
                            "HIGH",
                            "POTENTIAL",
                            "A success response schema includes a credential-related field.",
                            "An implementation following this schema may serialize private credentials.",
                            "Remove private fields from response models and verify the serialized response.",
                            component=f"operation/{count}",
                        )


def cloud_iam(doc, out):
    statements = doc["Statement"]
    for i, item in enumerate(statements if isinstance(statements, list) else [statements]):

        def wildcard(value):
            return value == "*" or isinstance(value, list) and "*" in value

        if (
            item.get("Effect") == "Allow"
            and wildcard(item.get("Action"))
            and wildcard(item.get("Resource"))
        ):
            out.flag(
                "IAM-WILDCARD",
                "HIGH",
                "POTENTIAL",
                "A statement permits all actions on all resources.",
                "Effective permissions also depend on boundaries, conditions and explicit denies.",
                "Restrict actions and resources and verify the effective policy.",
                component=f"/Statement/{i}",
            )


def android_manifest(text, out):
    if re.search(r"(?i)<!DOCTYPE|<!ENTITY", text):
        raise ValueError("Document declarations are unsupported.")
    root = ET.fromstring(text)
    ns = "{http://schemas.android.com/apk/res/android}"
    app = root.find("application")
    if app is not None and app.get(ns + "usesCleartextTraffic") == "true":
        out.flag(
            "AND-CLEARTEXT",
            "MEDIUM",
            "POTENTIAL",
            "Android manifest opts into cleartext traffic.",
            "Effective behavior depends on SDK level and network security configuration.",
            "Review domain-specific transport policy and require encrypted traffic.",
        )
    for elem in root.findall("uses-permission"):
        if elem.get(ns + "name") in {
            "android.permission.RECORD_AUDIO",
            "android.permission.CAMERA",
            "android.permission.READ_CONTACTS",
        }:
            out.observations.append(
                {
                    "category": "sensitive_permission_declared",
                    "follow_up": "Verify feature need and runtime consent.",
                }
            )


def review_config(name, text, mode, out, policies):
    base = PurePosixPath(name).name.lower()
    if base == "androidmanifest.xml" and mode in {"audit", "android", "remediation"}:
        android_manifest(text, out)
        return True
    if base.endswith(".rules") and mode in {"audit", "cloud", "remediation"}:
        for line, stmt in enumerate(text.splitlines(), 1):
            if re.search(
                r"\ballow\s+(?:read|write|read,\s*write)\s*:\s*if\s+true\s*;", stmt.split("//")[0]
            ):
                out.flag(
                    "CLOUD-RULE",
                    "HIGH",
                    "POTENTIAL",
                    "An explicit unconditional access rule is present.",
                    "Applicable records may be readable or writable by unintended users.",
                    "Scope the rule to authenticated principals and resource ownership.",
                    line,
                )
        return True
    if not base.endswith(".json"):
        return False
    doc = strict_json(text)
    if not isinstance(doc, dict):
        return False
    kind = doc.get("kind")
    if not isinstance(kind, str):
        kind = None
    if "openapi" in doc or "swagger" in doc:
        kind = "api"
    elif "agent_id" in doc and ("tools" in doc or "available_tools" in doc):
        kind = "permissions"
    elif "Statement" in doc:
        kind = "cloud"
    elif "flows" in doc:
        kind = "privacy"
    elif "boundaries" in doc:
        kind = "threat-model"
    kind = ALIASES.get(kind, kind)
    if mode not in {"audit", "remediation", kind}:
        return False
    if kind == "cloud" and "Statement" in doc:
        cloud_iam(doc, out)
    elif kind in CONTROLS:
        control_review(kind, doc, out)
    elif kind == "privacy":
        privacy(doc, out)
    elif kind == "permissions":
        manifests(doc, out, policies)
    elif kind == "tools":
        tool_metadata(doc, out, "")
    elif kind == "threat-model":
        threat(doc, out)
    elif kind == "api":
        openapi(doc, out)
    elif kind == "verify" and mode == "verify":
        from .verification import regression

        regression(doc, out)
    else:
        return False
    return True
