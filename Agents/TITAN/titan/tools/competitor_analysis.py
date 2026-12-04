"""Competitor comparison matrices from public, caller-supplied observations.

Every capability is tagged documented (public documentation with a URL), claimed
(marketing copy) or unknown. Observations older than the host's freshness limit are
flagged. TITAN does not fetch competitor sites; ORACLE or the host supplies observations.
"""

from datetime import date
from typing import Any

from ..schemas import TaskError
from .common import (
    ASSUMPTION,
    CALCULATED,
    GAP,
    INPUT,
    METHOD,
    PARTIAL,
    RECOMMENDATION,
    UNVERIFIED,
    add_source,
    base,
    check,
    citation_source,
    finding,
    step,
)
from .contracts import CCY, DATE, HTTPS, NOTE, NUM, STR, Tool, arr, enum, obj

NAME = {"type": "string", "minLength": 1, "maxLength": 80}
FEATURE = obj(
    {"name": NAME, "status": enum("documented", "claimed", "absent", "unknown"), "evidence_url": HTTPS},
    ["name", "status"],
)
COMPETITOR = obj(
    {
        "name": NAME,
        "type": enum("direct", "indirect", "alternative"),
        "url": HTTPS,
        "observed_on": DATE,
        "features": arr(FEATURE, 40, 0),
        "price": obj(
            {"amount": NUM, "currency": CCY, "period": enum("one_time", "month", "year", "project", "hour"), "url": HTTPS},
            ["amount", "currency", "period"],
        ),
        "positioning": NOTE,
        "channels": arr(STR, 10, 0),
        "strengths": arr(NOTE, 10, 0),
        "weaknesses": arr(NOTE, 10, 0),
        "customer_feedback": arr(obj({"summary": NOTE, "source": STR, "count": {"type": "integer", "minimum": 1}}, ["summary", "source"]), 10, 0),
    },
    ["name", "type", "observed_on"],
)
SCHEMA = obj(
    {
        "competitors": arr(COMPETITOR, 15),
        "our_offering": obj(
            {"name": NAME, "features": arr(NAME, 40, 0), "price": obj({"amount": NUM, "currency": CCY, "period": enum("one_time", "month", "year", "project", "hour")})},
            ["name", "features"],
        ),
        "criteria": arr(NAME, 30, 0),
    },
    ["competitors"],
)
MARK = {"documented": "yes", "claimed": "claimed", "absent": "no", "unknown": "?"}


def build(a: dict, ctx: Any, prior: Any) -> dict:
    out = base(INPUT, METHOD)
    today: date = ctx.today if ctx is not None else date.today()
    max_age = ctx.max_age_days if ctx is not None else 120
    comps = a["competitors"]
    if len({c["name"] for c in comps}) != len(comps):
        raise TaskError("duplicate_names", "Give each competitor a distinct name.")
    ours = a.get("our_offering")
    criteria = list(dict.fromkeys(a.get("criteria") or [f["name"] for c in comps for f in c.get("features", [])] + (ours["features"] if ours else [])))[:30]
    refs_by_comp: dict[str, list[str]] = {}
    for c in comps:
        refs = ["task-input"]
        if "url" in c:
            refs.append(add_source(out, citation_source({"name": f"{c['name']} public website", "url": c["url"], "date": c["observed_on"]})))
        refs_by_comp[c["name"]] = refs
        age = (today - date.fromisoformat(c["observed_on"])).days
        if age < 0:
            raise TaskError("date", f"{c['name']} has an observation date in the future.")
        if age > max_age:
            out["verification"].append(check("stale_competitor_data", "qualified", f"{c['name']} was observed {age} days ago (limit {max_age}). Features and prices may have changed."))
        for f in c.get("features", []):
            if f["status"] == "documented" and "evidence_url" not in f and "url" not in c:
                out["verification"].append(check("feature_evidence", "qualified", f"{c['name']} — '{f['name']}' is marked documented without a URL. Treated as unverified."))
        claimed = [f["name"] for f in c.get("features", []) if f["status"] == "claimed"]
        if claimed:
            out["findings"].append(finding(f"{c['name']} claims {', '.join(claimed)} in promotional material. These are claims, not verified capabilities.", UNVERIFIED, refs))
        for fb in c.get("customer_feedback", []):
            n = f" (n={fb['count']})" if "count" in fb else " (count not stated)"
            out["findings"].append(finding(f"Customer feedback on {c['name']} from {fb['source']}{n}: {fb['summary']}", PARTIAL if fb.get("count", 0) >= 10 else UNVERIFIED, refs))
    header = ["Capability"] + [c["name"] for c in comps] + ([ours["name"]] if ours else [])
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for crit in criteria:
        row = [crit]
        for c in comps:
            status = next((f["status"] for f in c.get("features", []) if f["name"] == crit), "unknown")
            row.append(MARK[status])
        if ours:
            row.append("planned" if crit in ours["features"] else "no")
        lines.append("| " + " | ".join(row) + " |")
    for label, key in (("Type", "type"), ("Observed", "observed_on")):
        lines.append("| " + " | ".join([label] + [c[key] for c in comps] + (["—"] if ours else [])) + " |")
    price_row = ["Public price"] + [f"{c['price']['amount']} {c['price']['currency']}/{c['price']['period']}" if "price" in c else "not supplied" for c in comps]
    if ours:
        price_row.append(f"{ours['price']['amount']} {ours['price']['currency']}/{ours['price']['period']}" if "price" in ours else "not set")
    lines.append("| " + " | ".join(price_row) + " |")
    all_refs = sorted({r for rs in refs_by_comp.values() for r in rs})
    out["findings"].insert(0, finding("Competitor matrix (yes = documented, claimed = marketing claim, no = absent, ? = unknown):\n" + "\n".join(lines), CALCULATED, all_refs))
    direct = [c for c in comps if c["type"] == "direct"]
    if ours:
        unique_ours = [f for f in ours["features"] if not any(f == x["name"] and x["status"] in {"documented", "claimed"} for c in comps for x in c.get("features", []))]
        parity_gaps = [
            crit for crit in criteria
            if crit not in ours["features"] and direct and all(any(x["name"] == crit and x["status"] == "documented" for x in c.get("features", [])) for c in direct)
        ]
        if unique_ours:
            out["findings"].append(finding(f"Possible differentiation: no listed competitor documents {', '.join(unique_ours)}. Customers must still value these features; confirm with interviews.", ASSUMPTION, all_refs))
        else:
            out["findings"].append(finding("Every planned feature is already offered or claimed by a listed competitor. Differentiation must come from something other than the feature list.", CALCULATED, all_refs))
        if parity_gaps:
            out["findings"].append(finding(f"All direct competitors document {', '.join(parity_gaps)}, which the planned offering lacks. Customers may treat these as table stakes.", CALCULATED, all_refs))
    if not direct:
        out["findings"].append(finding("No direct competitors are listed. Either the category is new, or competitors have not been researched yet.", GAP))
    if len(direct) >= 5:
        out["risks"].append(f"{len(direct)} direct competitors: the market is crowded and acquisition costs may be high.")
    for c in comps:
        for s in c.get("strengths", []):
            out["findings"].append(finding(f"{c['name']} strength (caller observation): {s}", ASSUMPTION, refs_by_comp[c["name"]]))
        for w in c.get("weaknesses", []):
            out["findings"].append(finding(f"{c['name']} weakness (caller observation): {w}", ASSUMPTION, refs_by_comp[c["name"]]))
    out["findings"].append(finding("Use public sources only. Do not pose as a customer, request confidential material or bypass access controls.", RECOMMENDATION, ["titan-method"]))
    if any("price" not in c for c in comps) or len(comps) < 3:
        out["next_steps"].append(step("delegation_suggestion", "Collect current public pricing and documented features for the named competitors, with observation dates and URLs.", "oracle"))
    out["limitations"].append("TITAN did not visit competitor websites. The matrix reflects the supplied observations on their stated dates.")
    return out


TOOL = Tool(
    "competitor_comparison_builder",
    "Build a competitor capability and price matrix, separating documented capabilities from promotional claims and flagging stale observations.",
    SCHEMA,
    build,
    category="analysis",
)
