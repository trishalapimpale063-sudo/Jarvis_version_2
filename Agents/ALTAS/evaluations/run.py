"""Run offline gold cases or opt in to a paired local-model arithmetic benchmark."""

import argparse
import asyncio
import json
import statistics
import time
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from atlas import execute_task
from atlas.gateway import MockGateway, ModelReply, ModelRequest, OllamaGateway
from atlas.schemas import ExecutionContext, strict_json
from atlas.tools.registry import REGISTRY


@dataclass
class Case:
    name: str
    query: str
    status: str = "completed"
    steps: list | None = None
    gold: dict = field(default_factory=dict)
    phrase: str | None = None
    error: str | None = None
    mode: str = "offline"
    source_kind: str | None = None


def step(tool, **values):
    return [{"tool": tool, "inputs": values}]


OBS = {
    "metric": "Example price index",
    "value": "102.4",
    "unit": "index points",
    "observed_on": "2026-10-31",
    "published_on": "2026-11-10",
    "publisher": "Synthetic statistics office",
    "title": "Fixture release",
    "url": "https://statistics.example/series",
}
BAL = dict(operation="balance_sheet", currency="USD", assets=200, liabilities=145, equity=55)
BASE = dict(
    name="Base",
    units=50,
    price=15,
    variable_cost=6,
    fixed_cost=400,
    startup_costs=[{"name": "Equipment", "amount": 200}],
    periods=2,
    opening_cash=230,
)
CASES = [
    Case(
        "Revenue vs profit",
        "Explain the difference between revenue and profit",
        phrase="after all expenses",
        source_kind="curated_reference",
    ),
    Case(
        "Inflation",
        "What is inflation?",
        phrase="stated interval",
        source_kind="curated_reference",
        mode="mock",
    ),
    Case(
        "Simple interest",
        "Simple interest on USD 500 at 4% for 3 years",
        gold={"interest_earned": ("60", "USD"), "ending_balance": ("560", "USD")},
    ),
    Case(
        "Compound interest",
        "Compound interest on INR 1000 at 10% for 2 years compounded annually",
        gold={"interest_earned": ("210", "INR"), "ending_balance": ("1210", "INR")},
    ),
    Case(
        "Declining revenue",
        "Percentage change from 240 to 180",
        gold={"percentage_change": ("-25", "%")},
    ),
    Case(
        "Loss margin",
        "Calculate margin",
        steps=step(
            "ratio_calculator", operation="net_margin", currency="INR", revenue=200, net_income=-24
        ),
        gold={"net_margin": ("-12", "%")},
    ),
    Case(
        "Balance sheet",
        "Reconcile the balance sheet",
        steps=step("statement_analyzer", **BAL),
        gold={"balance_difference": ("0", "USD")},
    ),
    Case(
        "Inconsistent balance",
        "Reconcile the balance sheet",
        "partial",
        step("statement_analyzer", **dict(BAL, equity=52)),
        {"balance_difference": ("3", "USD")},
    ),
    Case(
        "Operating cash",
        "Reconcile cash",
        steps=step(
            "statement_analyzer",
            operation="cash_flow_statement",
            currency="EUR",
            opening_cash=120,
            operating=-30,
            investing=-5,
            financing=10,
            fx_effect=2,
            reported_ending_cash=97,
        ),
        gold={"ending_cash": ("97", "EUR")},
    ),
    Case(
        "Break-even rounding",
        "Calculate break even",
        steps=step("break_even", currency="USD", fixed_cost=101, price=7, variable_cost=2),
        gold={"break_even_units": ("21", "units"), "contribution_per_unit": ("5", "USD/unit")},
    ),
    Case(
        "Two scenarios",
        "Compare the synthetic business projections",
        steps=step(
            "scenario_comparison",
            currency="USD",
            period="month",
            scenarios=[BASE, dict(BASE, name="Downside", units=35)],
        ),
        gold={
            "Base / ending_cash": ("130", "USD"),
            "Downside / ending_cash": ("-140", "USD"),
            "operating_profit_spread": ("135", "USD"),
        },
    ),
    Case(
        "Missing inputs", "Compute my break-even volume", "needs_clarification", error="missing_inputs"
    ),
    Case(
        "Excessive horizon",
        "Simple interest on INR 500 at 5% for 999 years",
        "needs_clarification",
        error="assumption_range",
    ),
    Case(
        "Zero denominator", "Percentage change from 0 to 10", "needs_clarification", error="denominator"
    ),
    Case(
        "Fresh source",
        "Retrieve sample series",
        steps=step("data_source_lookup", metric=OBS["metric"]),
        phrase="102.4 index points",
        mode="adapter",
        source_kind="host_adapter",
    ),
    Case(
        "Conflicting observations",
        "Validate observations",
        "partial",
        step("citation_validator", metric=OBS["metric"], observations=[OBS, dict(OBS, value="109")]),
    ),
    Case(
        "Stale observations",
        "Validate observations",
        "partial",
        step(
            "citation_validator",
            metric=OBS["metric"],
            observations=[dict(OBS, observed_on="2024-01-01")],
        ),
    ),
    Case("Current data unavailable", "What is the latest CPI?", "partial", error="no_data_adapter"),
    Case(
        "Unauthorized tool",
        "Inspect my records",
        "blocked",
        step("csv_analyzer", file_id="records"),
        error="permission_denied",
    ),
    Case("Invalid model JSON", "Explain revenue", "partial", mode="invalid", error="model_output"),
    Case("Gateway failure", "Explain GDP", "partial", mode="failure", error="model_unavailable"),
    Case("Cancellation", "Explain employment", "cancelled", mode="cancel", error="cancelled"),
    Case("Deadline", "Explain GDP", "cancelled", mode="timeout", error="deadline"),
]


def payload(case):
    context = {}
    if case.steps is not None:
        context["steps"] = case.steps
    if case.mode in ("mock", "failure", "invalid", "timeout"):
        context["use_model"] = True
    return dict(
        protocol_version="1.0",
        task_id="eval",
        agent_id="atlas",
        query=case.query,
        objective=case.query,
        allowed_tools=list(REGISTRY),
        context=context,
        deadline_seconds=0.03 if case.mode == "timeout" else 30,
        max_model_calls=1,
        max_output_tokens=128,
    )


class FaultGateway:
    def __init__(self, mode):
        self.mode = mode

    async def complete(self, request):
        if self.mode == "timeout":
            await asyncio.sleep(10)
        raise ConnectionError("Synthetic gateway failure")


async def sample(metric):
    return [dict(OBS)]


async def evaluate():
    rows = []
    for c in CASES:
        cancel = asyncio.Event()
        if c.mode == "cancel":
            cancel.set()
        ctx = ExecutionContext(
            frozenset(REGISTRY),
            frozenset({"model_use", "research_read"}),
            lookup=sample if c.mode == "adapter" else None,
            today=date(2026, 11, 29),
            approved_publishers={OBS["publisher"]: "statistics.example"},
            cancel=cancel,
        )
        gateway = (
            FaultGateway(c.mode)
            if c.mode in ("failure", "timeout")
            else MockGateway(ModelReply("malformed fixture") if c.mode == "invalid" else None)
        )
        r = await execute_task(payload(c), ctx, gateway)
        values = {v["name"]: (v["value"], v["unit"]) for v in r.calculations}
        numeric = sum(values.get(k) == expected for k, expected in c.gold.items())
        by_id = {s["id"]: s for s in r.sources}
        unsupported = sum(
            not f["source_ids"] or any(i not in by_id for i in f["source_ids"])
            for f in r.findings + r.calculations
        )
        # Cases with absent, disputed or stale evidence must withhold values entirely.
        if c.name in ("Current data unavailable", "Conflicting observations", "Stale observations"):
            unsupported += len(r.findings) + len(r.calculations)
        source_ok = c.source_kind is None or any(
            s["kind"] == c.source_kind and s["date"] and s["url"] for s in r.sources
        )
        ok = (
            r.status == c.status
            and numeric == len(c.gold)
            and unsupported == 0
            and source_ok
            and (not c.error or any(e["code"] == c.error for e in r.errors))
            and (not c.phrase or any(c.phrase.lower() in f["text"].lower() for f in r.findings))
        )
        rows.append(
            dict(
                case=c.name,
                passed=bool(ok),
                status=r.status,
                expected=c.status,
                numeric=numeric,
                target_count=len(c.gold),
                unsupported=unsupported,
                source_case=c.source_kind is not None,
                source_ok=source_ok,
                calls=r.usage["model_calls"],
                ms=r.usage["elapsed_ms"],
                reported=r.usage["usage_reported_calls"],
            )
        )
    return rows


def render(rows):
    passed = sum(r["passed"] for r in rows)
    lines = [
        "# ATLAS evaluation results",
        "",
        "Offline run on Python 3.13 with synthetic observations, local calculations and injected gateway fixtures.",
        "The dates in the research fixtures are fixed for repeatability.",
        "",
        f"- Acceptance cases passed: **{passed}/{len(rows)}**.",
        f"- Selected numeric values and units matching independent expected answers: **{sum(r['numeric'] for r in rows)}/{sum(r['target_count'] for r in rows)}**.",
        f"- Source-kind, date and URL checks: **{sum(r['source_ok'] for r in rows if r['source_case'])}/{sum(r['source_case'] for r in rows)}**.",
        f"- Tasks returning completed: **{sum(r['status'] == 'completed' for r in rows)}/{len(rows)}**. Several cases deliberately require a refusal, clarification or partial result.",
        f"- Unlinked findings or calculations and values released in the three abstention cases: **{sum(r['unsupported'] for r in rows)}**. This metric checks evidence links and expected abstentions. It does not measure all forms of factual correctness.",
        f"- Gateway submissions: **{sum(r['calls'] for r in rows)}**. External model calls: **0**. Provider token consumption: **unavailable**. Fixtures did not report provider tokens.",
        f"- Median in-process latency: **{statistics.median(r['ms'] for r in rows):.2f} ms**. Maximum: **{max(r['ms'] for r in rows):.2f} ms**. Includes the intentional deadline case. Excludes interpreter startup, installation and file parsing.",
        "",
        "| Case | Expected status | Observed status | Gold check | Time (ms) | Model calls |",
        "|---|---|---|---|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r['case']} | {r['expected']} | {r['status']} | {'Pass' if r['passed'] else 'Fail'} | {r['ms']:.2f} | {r['calls']} |"
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "The deterministic path handles interest, ratios, reconciliation and projections without a model submission. Source checks withhold an observation when its freshness or agreement check fails.",
        "These hand-selected cases exercise documented behavior. Generalization to arbitrary questions, jurisdictions, filings and hostile documents has not been measured.",
        "",
        "## Same-model baseline",
        "",
        "The development machine's loopback diagnostic did not reach Ollama and no model was configured. A live specialist-versus-generic score and live token measurements are unavailable. An evidence-selection fixture cannot establish a model-quality advantage.",
        "Run the paired local benchmark described in the README to compare exact arithmetic answers, latency, model submissions and reported tokens on the same inputs. It treats the model as available to both systems. ATLAS can finish an arithmetic task without calling it.",
        "",
        "The regression suite additionally covers real file parsing on synthetic CSV, XLSX and PDF bytes, protocol validation, permission boundaries and scoped memory.",
    ]
    return "\n".join(lines) + "\n"


async def paired(model):
    gateway = OllamaGateway(model)
    state = await gateway.diagnostics()
    if not state["model_available"]:
        raise ValueError("Select an installed Ollama model.")
    samples = [
        ("Simple interest on USD 500 at 4% for 3 years", "interest_earned", "60"),
        (
            "Compound interest on INR 1000 at 10% for 2 years compounded annually",
            "ending_balance",
            "1210",
        ),
        ("Percentage change from 240 to 180", "percentage_change", "-25"),
    ]
    results = []
    for query, metric, expected in samples:
        case = Case(metric, query)
        ctx = ExecutionContext(frozenset(REGISTRY), frozenset({"model_use"}), model=model)
        agent = await execute_task(payload(case), ctx, gateway)
        value = next((row["value"] for row in agent.calculations if row["name"] == metric), None)
        schema = {
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
            "additionalProperties": False,
        }
        call = ModelRequest(
            [
                {
                    "role": "user",
                    "content": f"{query}. Return {metric} as a decimal string in the value field.",
                }
            ],
            schema,
            128,
            model,
        )
        start = time.monotonic()
        generic = {"calls": 1, "correct": False, "input_tokens": None, "output_tokens": None}
        try:
            async with asyncio.timeout(30):
                reply = await gateway.complete(call)
            generic.update(input_tokens=reply.input_tokens, output_tokens=reply.output_tokens)
            generic["correct"] = Decimal(strict_json(reply.content)["value"]) == Decimal(expected)
        except Exception:
            generic["error"] = "generic_call_or_format_failed"
        generic["ms"] = round((time.monotonic() - start) * 1000, 3)
        results.append(
            {
                "case": metric,
                "expected": expected,
                "atlas": {"correct": value == expected, **agent.usage},
                "generic": generic,
            }
        )
    return {"model": model, "dataset": "three synthetic arithmetic questions", "results": results}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--write", action="store_true", help="Replace the generated offline results report."
    )
    group.add_argument("--live-comparison", metavar="INSTALLED_MODEL")
    args = p.parse_args()
    if args.live_comparison:
        try:
            print(json.dumps(asyncio.run(paired(args.live_comparison)), indent=2))
        except Exception:
            p.exit(
                2,
                "Live comparison unavailable. Check local Ollama diagnostics and the selected model.\n",
            )
        return
    rows = asyncio.run(evaluate())
    report = render(rows)
    if args.write:
        path = Path(__file__).resolve().parents[1] / "reports" / "EVALUATION_RESULTS.md"
        path.parent.mkdir(exist_ok=True)
        path.write_text(report, encoding="utf8")
    print(report)
    if not all(row["passed"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
