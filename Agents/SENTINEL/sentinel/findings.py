"""Evidence-safe report data. Only rule-authored prose enters narrative fields."""

import hashlib
import re
from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath

TOKEN = re.compile(
    r"(?i)(?:gh[pousr]_[\w-]{12,}|github_pat_[\w-]{10,}|sk-[\w-]{12,}|AKIA[A-Z0-9]{16}|eyJ[\w-]+\.[\w-]+\.[\w-]+|AIza[\w-]{24,})"
)
PUBLIC_NAMES = frozenset(
    (
        "app.py main.py settings.py auth.py config.py .env .env.example requirements.txt "
        "pyproject.toml package.json package-lock.json yarn.lock pnpm-lock.yaml poetry.lock uv.lock Pipfile.lock "
        "AndroidManifest.xml build.gradle build.gradle.kts data_flow.json permissions.json architecture.json "
        "agent.json openapi.json events.jsonl policy.json memory.json remote.json cloud.json windows.json "
        "firestore.rules verify.json README.md METADATA"
    ).split()
)


def locator(name):
    # Keep private directory names, arbitrary filenames and identifiers out of exports.
    base = PurePosixPath(name).name
    ref = hashlib.sha256(name.encode()).hexdigest()[:16]
    return (base if base in PUBLIC_NAMES else "file") + "@" + ref


@dataclass(frozen=True)
class Issue:
    rule: str
    severity: str
    status: str
    evidence: str
    impact: str
    correction: str
    line: int = 0
    component: str = ""
    method: str = "Static configuration inspection"

    def export(self, asset):
        key = f"{asset}:{self.rule}:{self.line}:{self.component}"
        return {
            "id": hashlib.sha256(key.encode()).hexdigest()[:20],
            "location": asset,
            **asdict(self),
            "confidence": "direct observation"
            if self.status == "CONFIRMED"
            else "requires contextual validation",
            "severity_rationale": self.impact,
            "remediation": {
                "change": self.correction,
                "benefit": self.impact,
                "alternative": "Restrict use of the affected component until review.",
                "dependencies": "Component owner approval and a representative test environment.",
                "regression_risk": "Existing callers may depend on the current behavior.",
                "verify": "Repeat the named check and exercise the intended allowed and denied cases.",
                "rollback": "Retain a reviewed previous configuration and restrict access if rollback is required.",
            },
        }


@dataclass
class Review:
    issues: list = field(default_factory=list)
    controls: list = field(default_factory=list)
    inventory: list = field(default_factory=list)
    observations: list = field(default_factory=list)
    checks: list = field(default_factory=list)
    limitations: list = field(default_factory=list)

    def flag(self, *args, **kwargs):
        # Keep temporary per-file output bounded even before aggregation.
        if len(self.issues) < 97:
            self.issues.append(Issue(*args, **kwargs))
