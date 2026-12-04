"""Verifier for immutable host-approved artifact snapshots. No filesystem access."""

import hashlib
from dataclasses import dataclass

from .schemas import strict_json
from .workflow import require, string


@dataclass(frozen=True)
class ArtifactCheck:
    reference: str
    expected_sha256: str
    # Optionally require an independently observed structured field value.
    field: str | None = None
    value: object = None


class SnapshotVerifier:
    def __init__(self, project, task, attempt, receipt, checks, snapshots, outcome="pass"):
        self.binding = (project, task, attempt, receipt)
        self.checks = dict(checks)
        self.snapshots = dict(snapshots)
        self.outcome = string(outcome, "verified outcome", 128)

    def __call__(self, p, k, a, receipt, criteria):
        require((p, k, a, receipt) == self.binding, "Verifier binding mismatch.")
        require(set(criteria) == self.checks.keys(), "Incomplete verification specification.")
        evidence = {}
        for criterion in criteria:
            check = self.checks[criterion]
            blob = self.snapshots.get(check.reference)
            require(
                isinstance(blob, bytes) and len(blob) <= 2_000_000,
                "Missing or oversized artifact snapshot.",
            )
            digest = hashlib.sha256(blob).hexdigest()
            require(digest == check.expected_sha256, "Artifact digest mismatch.")
            if check.field is not None:
                observed = strict_json(blob.decode("utf8"))
                require(
                    type(observed) is dict
                    and check.field in observed
                    and type(observed[check.field]) is type(check.value)
                    and observed[check.field] == check.value,
                    "Acceptance observation mismatch.",
                )
            evidence[criterion] = f"sha256:{digest}"
        return evidence, self.outcome
