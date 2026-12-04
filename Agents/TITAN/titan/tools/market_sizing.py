"""TAM / SAM / SOM estimation: top-down, bottom-up and scenarios, with provenance disclosure."""

from decimal import Decimal

from ..schemas import TaskError
from .common import (
    ASSUMPTION,
    GAP,
    INPUT,
    METHOD,
    PARTIAL,
    base,
    check,
    deterministic,
    display,
    finding,
    number,
    percent,
    quant,
    record,
    rounded,
    weakest,
)
from .contracts import CCY, DATE, NUM, QUANT, STR, Tool, arr, obj, variant

NAME = {"type": "string", "minLength": 1, "maxLength": 60}
SCOPE = {"currency": CCY, "geography": STR, "reference_date": DATE, "period": {"enum": ["year", "month"]}}
CLAIMS = {"claimed_tam": NUM, "claimed_sam": NUM, "claimed_som": NUM, "review_share_pct": NUM}


def pct(out: dict, q: dict, label: str) -> tuple[Decimal, str, list[str]]:
    value, basis, refs = quant(out, q, label)
    return percent(value, label), basis, refs


def emit(out: dict, a: dict, prefix: str, tam: tuple, sam: tuple, som: tuple, formulas: tuple[str, str, str]) -> None:
    unit = f"{a['currency']} per {a['period']}"
    for (name, (value, basis, refs)), formula in zip((("tam", tam), ("sam", sam), ("som", som)), formulas, strict=True):
        record(out, {k: a[k] for k in SCOPE}, prefix + name, value, unit, formula, basis, refs)
    all_cited = all(x[1] == "user_supplied" for x in (tam, sam, som))
    label = PARTIAL if all_cited else ASSUMPTION
    out["findings"].append(
        finding(
            f"{prefix or ''}Estimated TAM {display(tam[0].quantize(Decimal(1)))}, SAM {display(sam[0].quantize(Decimal(1)))}, "
            f"SOM {display(som[0].quantize(Decimal(1)))} {unit} for {a['geography']} as of {a['reference_date']}. "
            + (
                "Inputs carry caller-supplied citations that TITAN has not independently verified."
                if all_cited
                else "At least one input is an assumption or illustrative value, so this is a hypothesis, not a verified market size."
            ),
            label,
            sorted({r for x in (tam, sam, som) for r in x[2]}),
        )
    )
    if tam[0] > 0:
        share = som[0] / sam[0] * 100 if sam[0] else Decimal(0)
        threshold = percent(a.get("review_share_pct", 5), "Review threshold")
        if share > threshold:
            out["verification"].append(
                check(
                    "obtainable_share",
                    "qualified",
                    f"SOM is {rounded(share)}% of SAM, above the {display(threshold)}% review threshold. "
                    "Justify it with sales capacity, channel reach and conversion evidence.",
                )
            )
    for key, (value, _, _) in (("claimed_tam", tam), ("claimed_sam", sam), ("claimed_som", som)):
        if key in a:
            claimed = number(a[key])
            gap = record(out, {key: a[key]}, key + "_minus_recomputed", claimed - value, unit, f"{key} - recomputed {key[-3:]}", "user_supplied")
            ok = abs(gap) <= abs(value) * Decimal("0.005")
            out["verification"].append(
                check(
                    "claimed_" + key[-3:],
                    "passed" if ok else "failed",
                    f"The claimed {key[-3:].upper()} {display(claimed)} "
                    + ("matches the recomputed value within 0.5%." if ok else f"differs from the recomputed {display(value.quantize(Decimal(1)))} by {display(gap.quantize(Decimal(1)))}."),
                )
            )
    out["limitations"].append(
        f"Scope: {a['geography']}, {a['period']}ly values, reference date {a['reference_date']}. Results change with segment definitions and data vintage."
    )


def top_down(a: dict, out: dict, prefix: str = "") -> tuple:
    tam = quant(out, a["total_market"], prefix + "Total market value")
    sam_pct = pct(out, a["serviceable_pct"], prefix + "Serviceable share")
    som_pct = pct(out, a["obtainable_pct"], prefix + "Obtainable share")
    sam = (tam[0] * sam_pct[0] / 100, weakest(tam[1], sam_pct[1]), tam[2] + sam_pct[2])
    som = (sam[0] * som_pct[0] / 100, weakest(sam[1], som_pct[1]), sam[2] + som_pct[2])
    emit(out, a, prefix, tam, sam, som, ("total_market", "tam * serviceable_pct / 100", "sam * obtainable_pct / 100"))
    out["assumptions"].append("Top-down shares apply uniformly across the market. Validate them with a bottom-up count.")
    return tam, sam, som


def bottom_up(a: dict, out: dict, prefix: str = "") -> tuple:
    tam_v, sam_v, bases, refs = Decimal(0), Decimal(0), [], []
    for seg in a["segments"]:
        values = [quant(out, seg[k], f"{prefix}{seg['name']} {k.replace('_', ' ')}") for k in ("customers", "purchases_per_period", "price")]
        if any(v[0] < 0 for v in values):
            raise TaskError("negative_input", "Segment counts, frequencies and prices must be nonnegative.")
        value = values[0][0] * values[1][0] * values[2][0]
        record(out, seg, f"{prefix}{seg['name']} / segment_value", value, f"{a['currency']} per {a['period']}", "customers * purchases_per_period * price", weakest(*(v[1] for v in values)), [r for v in values for r in v[2]])
        tam_v += value
        sam_v += value if seg["serviceable"] else 0
        bases += [v[1] for v in values]
        refs += [r for v in values for r in v[2]]
    som_pct = pct(out, a["obtainable_pct"], prefix + "Obtainable share")
    basis = weakest(*bases)
    tam, sam = (tam_v, basis, refs), (sam_v, basis, refs)
    som = (sam_v * som_pct[0] / 100, weakest(basis, som_pct[1]), refs + som_pct[2])
    emit(out, a, prefix, tam, sam, som, ("sum(segment customers * purchases * price)", "sum over serviceable segments", "sam * obtainable_pct / 100"))
    if not any(seg["serviceable"] for seg in a["segments"]):
        out["findings"].append(finding("No segment is marked serviceable, so SAM and SOM are zero.", GAP))
    return tam, sam, som


def scenarios(a: dict, out: dict) -> None:
    names, soms = set(), []
    for s in a["scenarios"]:
        if s["name"] in names:
            raise TaskError("scenario_names", "Give each scenario a distinct name.")
        names.add(s["name"])
        merged = {**{k: a[k] for k in SCOPE}, **s}
        result = (top_down if "total_market" in s else bottom_up)(merged, out, s["name"] + " / ")
        soms.append(result[2][0])
    record(out, {"scenarios": sorted(names)}, "som_range", max(soms) - min(soms), f"{a['currency']} per {a['period']}", "max(SOM) - min(SOM)", "hypothetical")
    out["findings"].append(finding("Scenario spread shows sensitivity to the assumptions, not the probability of any outcome.", ASSUMPTION, ["titan-method"]))


def run(a: dict) -> dict:
    out = base(INPUT, METHOD)
    {"top_down": top_down, "bottom_up": bottom_up, "scenario": scenarios}[a["operation"]](a, out)
    out["limitations"].append("TITAN does not supply market data. Every figure comes from the inputs. Use ORACLE to source and verify market statistics.")
    return out


SEGMENT = obj(
    {"name": NAME, "customers": QUANT, "purchases_per_period": QUANT, "price": QUANT, "serviceable": {"type": "boolean"}}
)
TOP = {"total_market": QUANT, "serviceable_pct": QUANT, "obtainable_pct": QUANT}
BOTTOM = {"segments": arr(SEGMENT, 20), "obtainable_pct": QUANT}
SCHEMA = {
    "oneOf": [
        variant("top_down", {**SCOPE, **TOP}, CLAIMS),
        variant("bottom_up", {**SCOPE, **BOTTOM}, CLAIMS),
        variant(
            "scenario",
            {
                **SCOPE,
                "scenarios": arr(
                    {"oneOf": [obj({"name": NAME, **TOP}), obj({"name": NAME, **BOTTOM})]},
                    5,
                    2,
                ),
            },
            {"review_share_pct": NUM},
        ),
    ]
}

TOOL = Tool(
    "market_sizing_calculator",
    "TAM, SAM and SOM by top-down, bottom-up or scenario methods. Every input declares its provenance.",
    SCHEMA,
    deterministic(run),
    category="calculation",
)
