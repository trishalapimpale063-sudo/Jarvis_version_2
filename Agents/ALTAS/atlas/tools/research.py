"""Read-only observation lookup. The host owns series definitions and data acquisition."""

import hashlib
from datetime import date
from decimal import localcontext
from urllib.parse import urlsplit

from ..schemas import Status, TaskError
from .contracts import NUM, STR, Tool, arr, check_schema, obj
from .finance import check, display, finding, number

OBS = obj(
    {
        "metric": STR,
        "value": NUM,
        "unit": STR,
        "observed_on": STR,
        "published_on": STR,
        "publisher": STR,
        "title": STR,
        "url": STR,
    }
)


def assess(rows, metric, ctx, from_adapter, compare_to=None):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 40:
        raise TaskError(
            "no_data",
            "No bounded observation set is available for the requested series.",
            Status.PARTIAL,
        )
    out = {"sources": [], "findings": [], "verification": [], "limitations": []}
    eligible = []
    for row in rows:
        check_schema(row, OBS)
        try:
            obs, pub = [date.fromisoformat(row[k]) for k in ("observed_on", "published_on")]
            url = urlsplit(row["url"])
            trusted = (
                url.scheme == "https"
                and url.username is None
                and url.password is None
                and url.port in (None, 443)
                and url.hostname is not None
                and ctx.approved_publishers.get(row["publisher"]) == url.hostname
            )
            value = number(row["value"])
        except (ValueError, TypeError):
            trusted = False
        if not trusted or row["metric"].casefold() != metric.casefold():
            out["verification"].append(
                check(
                    "source_identity",
                    "failed",
                    "Excluded an unapproved publisher, origin or series identifier.",
                )
            )
            continue
        if not obs <= pub <= ctx.today:
            out["verification"].append(
                check(
                    "source_dates", "failed", "Excluded an inconsistent observation or publication date."
                )
            )
            continue
        sid = (
            "ref-"
            + hashlib.sha256(
                repr((row["url"], row["title"], row["publisher"], row["published_on"])).encode()
            ).hexdigest()[:20]
        )
        source = {
            "id": sid,
            "name": row["publisher"] + " — " + row["title"],
            "date": pub.isoformat(),
            "url": row["url"],
            "kind": "host_adapter" if from_adapter else "supplied_citation",
            "limitation": "Host-supplied provenance. ATLAS checks metadata without independently fetching the publication.",
        }
        out["sources"].append(source)
        eligible.append((obs, row["unit"], value, sid))
    if not eligible:
        out["limitations"].append("No eligible source supports a value.")
        return out
    newest = max(row[0] for row in eligible)
    latest = [row for row in eligible if row[0] == newest]
    if len({(unit, n) for _, unit, n, _ in latest}) != 1:
        out["verification"].append(
            check(
                "series_agreement",
                "failed",
                "Sources disagree on the value or unit for the same series and date.",
            )
        )
        out["limitations"].append(
            "Resolve series definitions, units and release vintages before using a value."
        )
        return out
    if (ctx.today - newest).days > ctx.max_age_days:
        out["verification"].append(
            check(
                "freshness",
                "failed",
                f"The newest observation ({newest}) exceeds the host freshness window.",
            )
        )
        out["limitations"].append("Current data is unavailable.")
        return out
    out["verification"].append(
        check(
            "source_metadata",
            "passed",
            f"Matched series, approved HTTPS origin and observation date {newest}.",
        )
    )
    if from_adapter:
        _, unit, value, _ = latest[0]
        out["findings"].append(
            finding(
                f"{metric} was {display(value)} {unit} for the observation dated {newest}.",
                tuple(dict.fromkeys(row[3] for row in latest))[:24],
            )
        )
        if compare_to is not None:
            try:
                prior_date = date.fromisoformat(compare_to)
            except ValueError as exc:
                raise TaskError("invalid_period", "Use an ISO observation date for compare_to.") from exc
            previous = [row for row in eligible if row[0] == prior_date]
            comparable = {(u, v) for _, u, v, _ in previous}
            if prior_date >= newest or len(comparable) != 1 or previous[0][1] != unit:
                out["verification"].append(
                    check(
                        "period_comparison",
                        "failed",
                        "The comparison requires one consistent earlier value in the same unit on the specified date.",
                    )
                )
            else:
                with localcontext() as arithmetic:
                    arithmetic.prec = 60
                    delta = value - previous[0][2]
                change_unit = (
                    "percentage points" if unit.casefold() in {"percent", "%", "percentage"} else unit
                )
                out["calculations"] = [
                    {
                        "name": "period_change",
                        "value": display(delta),
                        "unit": change_unit,
                        "formula": "latest observation minus comparison observation",
                        "basis": "user_supplied",
                        "inputs": {
                            "from": compare_to,
                            "to": newest.isoformat(),
                            "old": display(previous[0][2]),
                            "new": display(value),
                            "unit": unit,
                        },
                        "source_ids": list(dict.fromkeys([previous[0][3], latest[0][3]])),
                    }
                ]
    else:
        out["findings"].append(
            finding(
                "Citation metadata passes the supplied publisher, date and agreement checks.",
                (latest[0][3],),
            )
        )
    return out


async def lookup(args, ctx, prior):
    if ctx.lookup is None:
        raise TaskError(
            "no_data_adapter", "No approved data adapter is available for this series.", Status.PARTIAL
        )
    try:
        rows = await ctx.lookup(args["metric"])
    except Exception as exc:
        raise TaskError(
            "data_unavailable", "The approved adapter could not retrieve observations.", Status.PARTIAL
        ) from exc
    return assess(rows, args["metric"], ctx, True, args.get("compare_to"))


def validate(args, ctx, prior):
    return assess(args["observations"], args["metric"], ctx, False)


TOOLS = [
    Tool(
        "data_source_lookup",
        "Look up the latest eligible observation for an exact series through a host adapter.",
        obj({"metric": STR, "compare_to": STR}, ["metric"]),
        lookup,
        "research_read",
    ),
    Tool(
        "citation_validator",
        "Check citation metadata, freshness, units and agreement.",
        obj({"metric": STR, "observations": arr(OBS, 40)}),
        validate,
    ),
]
