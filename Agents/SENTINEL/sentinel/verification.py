"""Execute fixed data-only assertions against a supplied declarative access policy."""

import json
from dataclasses import dataclass

from .findings import Review
from .scope import digest


@dataclass(frozen=True)
class Case:
    name: str
    role: str
    operation: str
    owner: bool
    expected: bool


CASES = (
    Case("owner can read", "member", "read", True, True),
    Case("cross-account read denied", "member", "read", False, False),
    Case("anonymous read denied", "anonymous", "read", True, False),
    Case("member administration denied", "member", "admin", True, False),
    Case("administrator can administer", "admin", "admin", True, True),
    Case("unknown operation denied", "member", "unknown", True, False),
)


def regression(doc, out):
    if "before" in doc or "after" in doc:
        if not isinstance(doc.get("before"), dict) or not isinstance(doc.get("after"), dict):
            raise ValueError("Supply both policy revisions.")
        previous, current = Review(), Review()
        check_policy(doc["before"], previous)
        check_policy(doc["after"], current)
        failures_before = {c["check"] for c in previous.checks if c["status"] == "failed"}
        failures_after = {c["check"] for c in current.checks if c["status"] == "failed"}
        revisions = {
            key: digest(json.dumps(doc[key], sort_keys=True, separators=(",", ":")).encode())
            for key in ("before", "after")
        }
        out.checks.extend(current.checks)
        out.issues.extend(current.issues)
        out.observations.append(
            {
                "category": "policy_regression_comparison",
                "policy_digests": revisions,
                "corrected_checks": sorted(failures_before - failures_after),
                "new_failures": sorted(failures_after - failures_before),
                "remaining_failures": sorted(failures_after),
                "verified_scope": "Six fixed cases in the supplied declarative policies.",
            }
        )
        return
    check_policy(doc, out)


def check_policy(doc, out):
    policy = doc.get("policy", doc)
    rules = policy.get("rules")
    if policy.get("default") not in {"deny", "allow"} or not isinstance(rules, list) or len(rules) > 100:
        raise ValueError("Unknown access policy format.")
    for rule in rules:
        if (
            not isinstance(rule, dict)
            or set(rule) != {"role", "operation", "ownership"}
            or rule["role"] not in {"member", "admin", "anonymous", "*"}
            or rule["operation"] not in {"read", "admin", "*"}
            or rule["ownership"] not in {"own", "any"}
        ):
            raise ValueError("Invalid access rule.")
    for case in CASES:
        matches = any(
            r["role"] in (case.role, "*")
            and r["operation"] in (case.operation, "*")
            and (r["ownership"] == "any" or case.owner)
            for r in rules
        )
        allowed = matches or policy["default"] == "allow"
        ok = allowed == case.expected
        out.checks.append(
            {
                "check": case.name,
                "status": "passed" if ok else "failed",
                "detail": "Evaluated against the supplied policy with a synthetic identity.",
            }
        )
        if not ok:
            out.flag(
                "VERIFY-POLICY",
                "HIGH",
                "CONFIRMED",
                "Regression failed: " + case.name + ".",
                "A required access-control outcome differs from the policy decision.",
                "Correct the smallest applicable rule and rerun all allowed and denied cases.",
                component=case.name,
                method="Executable declarative policy regression",
            )


def integrity(name, data_hash, baseline, expected, out):
    from .scope import FINGERPRINT

    previous = baseline.get(name)
    if previous is not None and (not isinstance(previous, str) or not FINGERPRINT.fullmatch(previous)):
        raise ValueError("Invalid approved baseline digest.")
    state = "new" if previous is None else "unchanged" if previous == data_hash else "changed"
    out.observations.append(
        {
            "category": "integrity",
            "previous": previous,
            "current": data_hash,
            "state": state,
            "expected": name in expected if state != "unchanged" else None,
        }
    )
    if state == "changed" and name not in expected:
        out.flag(
            "INT-CHANGE",
            "LOW",
            "CONFIRMED",
            "Content hash differs from the approved baseline.",
            "The change requires attribution to a release or a user edit.",
            "Compare with the approved release and record the disposition.",
        )


INCIDENT_PLAN = [
    ["Initial assessment", "Check the event time, component and corroborating records."],
    ["Evidence preservation", "Preserve approved originals and record hashes before changes."],
    ["Containment", "Ask the responsible owner to authorize a scoped containment measure if warranted."],
    [
        "Credential and account protection",
        "Review access history and rotate confirmed exposed credentials through their owner.",
    ],
    ["Remediation", "Assign a reviewed correction with an owner and rollback plan."],
    ["Recovery verification", "Retest the affected control with allowed and denied cases."],
    ["Lessons learned", "Document evidence, remaining uncertainty and follow-up ownership."],
]
