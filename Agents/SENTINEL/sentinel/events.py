"""Application-supplied JSON Lines only. Free text, usernames and identifiers are discarded."""

from collections import Counter
from datetime import datetime

from .schemas import strict_json

CATEGORIES = {
    "authentication_failure",
    "permission_denied",
    "application_error",
    "request_failed",
    "unexpected_tool",
    "configuration_change",
    "dependency_warning",
    "connection_failure",
    "resource_limit",
}
COMPONENTS = {"desktop", "android", "relay", "agent", "api", "storage", "auth", "scheduler"}


def analyze(text, out, budget):
    counts = Counter()
    for line, raw in enumerate(text.splitlines(), 1):
        if not raw.strip():
            continue
        budget.charge("records")
        try:
            event = strict_json(raw)
            category = event["category"]
            ts = datetime.fromisoformat(event["timestamp"])
            if ts.tzinfo is None or not isinstance(category, str) or category not in CATEGORIES:
                raise ValueError
        except (ValueError, TypeError, KeyError, RecursionError):
            out.limitations.append("An event was malformed or used an unrecognized category.")
            continue
        component = event.get("component")
        component = component if isinstance(component, str) and component in COMPONENTS else "unspecified"
        counts[(category, component)] += 1
        out.observations.append(
            {
                "line": line,
                "timestamp": ts.isoformat(),
                "category": category,
                "component": component,
                "status": "RECORDED_EVENT",
                "explanation": "Application-reported event. Cause requires corroboration.",
                "follow_up": "Correlate the timestamp with approved session and deployment records.",
            }
        )
    for (category, component), count in counts.items():
        if count >= 3 and category in {"authentication_failure", "request_failed", "connection_failure"}:
            out.flag(
                "EVENT-REPEAT",
                "LOW",
                "POTENTIAL",
                f"The supplied log records {count} events of type {category} for {component}.",
                "Retries, user mistakes and operational faults can produce this pattern.",
                "Check the time window, session history and component health before escalating.",
                component=component,
                method="Count within one supplied log",
            )
