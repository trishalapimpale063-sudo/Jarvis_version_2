"""Evidence checks shared by all analysis steps."""

from decimal import Decimal, InvalidOperation

from .schemas import Status, TaskError
from .tools.contracts import OUTPUT, check_schema


def merge(result, bundle):
    check_schema(bundle, OUTPUT, output=True)
    sources = {s["id"]: s for s in result.sources}
    for source in bundle.get("sources", []):
        if source["id"] in sources and sources[source["id"]] != source:
            raise TaskError("source_collision", "A source ID has conflicting metadata.", Status.FAILED)
        sources[source["id"]] = source
    findings, calculations = bundle.get("findings", []), bundle.get("calculations", [])
    checks = list(bundle.get("verification", []))
    for row in [*findings, *calculations]:
        if not set(row["source_ids"]).issubset(sources):
            raise TaskError("unsupported_claim", "A finding references missing evidence.", Status.FAILED)
    for row in calculations:
        try:
            if not Decimal(row["value"]).is_finite():
                raise InvalidOperation
        except InvalidOperation as exc:
            raise TaskError(
                "invalid_calculation", "A calculation returned an invalid value.", Status.FAILED
            ) from exc
    if calculations:
        checks.append(
            {
                "check": "calculation_contract",
                "status": "passed",
                "detail": "Finite decimal results include units, formula, input values and provenance.",
            }
        )
    if not (findings or calculations or checks):
        raise TaskError("empty_output", "No verifiable output was produced.", Status.PARTIAL)
    result.sources = list(sources.values())
    for key in ("calculations", "findings", "risks", "limitations", "assumptions"):
        getattr(result, key).extend(bundle.get(key, []))
    result.verification.extend(checks)
