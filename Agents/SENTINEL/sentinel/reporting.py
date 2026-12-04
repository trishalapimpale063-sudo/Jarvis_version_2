"""All narrative is composed from sanitized result fields."""

import json


def assessment(result):
    return result.calculations[0]["inputs"].get("security_assessment", {}) if result.calculations else {}


def format_report(result, fmt):
    if fmt == "json":
        return json.dumps(result.to_dict(), indent=2, ensure_ascii=True, allow_nan=False)
    report = assessment(result)
    title = "# " if fmt == "markdown" else ""
    section = "## " if fmt == "markdown" else ""
    lines = [title + "SENTINEL security assessment", "", result.summary, ""]
    fields = [
        ("Scope", [report.get("scope", "No authorized evidence collected.")]),
        ("Method", [report.get("method", "Request validation")]),
        ("Evidence", [f"{a['ref']} ({a['bytes']} bytes)" for a in report.get("assets", [])]),
        ("Existing controls", [c["ref"] + " " + c["control"] for c in report.get("controls", [])]),
    ]
    for label, items in fields:
        lines.extend([section + label, "", *("- " + i for i in items), ""])
    for status in ("CONFIRMED", "POTENTIAL"):
        lines.extend([section + status.title() + " findings", ""])
        matches = [i for i in report.get("issues", []) if i["status"] == status]
        if not matches:
            lines.append("None recorded in the assessed evidence.")
        for row in matches:
            evidence = (
                row["location"] + (f" line {row['line']}" if row["line"] else "") + " " + row["component"]
            )
            lines.extend(
                [
                    f"- {row['rule']} [{row['severity']}] {row['evidence']}",
                    f"  Evidence: {evidence.strip()}",
                    "  Impact: " + row["impact"],
                    "  Correction: " + row["correction"],
                    "  Verification: " + row["remediation"]["verify"],
                    "  Rollback: " + row["remediation"]["rollback"],
                ]
            )
        lines.append("")
    for label, items in [
        (
            "Dependency inventory",
            [
                f"{i['package']} {i['declared'] or '(unresolved)'} · {i['advisory_status']}"
                for i in report.get("inventory", [])
            ],
        ),
        ("Observations", [json.dumps(o, ensure_ascii=True) for o in report.get("observations", [])]),
        (
            "Verification",
            [v["status"] + " · " + v["check"] + " · " + v["detail"] for v in result.verification],
        ),
        ("Residual risks", result.risks),
        ("Limitations", result.limitations),
        ("Next steps", [s["objective"] for s in result.suggested_next_steps]),
        ("Incident response", [" / ".join(i) for i in report.get("incident_response_plan", [])]),
    ]:
        if items:
            lines.extend([section + label, "", *("- " + i for i in items), ""])
    return "\n".join(lines).rstrip()
