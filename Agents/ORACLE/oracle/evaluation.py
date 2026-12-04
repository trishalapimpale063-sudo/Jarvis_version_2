"""Labeled synthetic corpus. Ground truth lives in cases.json, outside the verifier."""

import json
import statistics
import time
from datetime import date
from importlib.resources import files

from .gateway import ModelRequest
from .providers import MockProvider
from .records import Passage, Source
from .registry import REGISTRY
from .schemas import ExecutionContext, strict_json
from .workflow import research

TODAY = date(2026, 11, 30)


def cases():
    return json.loads(files("oracle").joinpath("cases.json").read_text(encoding="utf8"))


def fixture(case):
    return [
        Source(
            f"https://fixture.example/{case['id']}/{i}",
            f"Synthetic record {i + 1}",
            [Passage("record", s)] if case.get("access") != "metadata" else [],
            "fixture",
            case.get("access", "full_text"),
            f"Synthetic publisher {i + 1}",
            case.get("category", "institutional_report"),
            case.get("published", "2026-10-20"),
            case.get("event"),
        )
        for i, s in enumerate(case["passages"])
    ]


async def run_case(c, gateway=None):
    corpus = fixture(c)
    req = {
        "protocol_version": "1.0",
        "agent_id": "oracle",
        "task_id": c["id"],
        "query": c["claim"],
        "objective": c["claim"],
        "allowed_tools": list(REGISTRY),
        "max_model_calls": int(gateway is not None),
        "max_output_tokens": 256,
        "context": {
            "mode": "verify",
            "current": c.get("current", False),
            "claims": [c["claim"]],
            "use_model": gateway is not None,
        },
    }
    host = ExecutionContext(
        frozenset(REGISTRY),
        frozenset({"research_read", "model_use"}),
        providers=(MockProvider(corpus),),
        today=TODAY,
        allow_query_export=gateway is not None,
    )
    return await research(req, host, gateway), corpus


def ratio(n, d):
    return round(n / d, 5) if d else None


async def evaluate():
    results = []
    times = []
    correct = conflicts = completed = 0
    expected = found = actual_citations = links = valid = 0
    unsupported = decisive = fresh = fresh_ok = 0
    searches = model_calls = tool_calls = tokens = 0
    for c in cases():
        start = time.perf_counter_ns()
        r, corpus = await run_case(c)
        times.append((time.perf_counter_ns() - start) / 1e6)
        expected_ids = {corpus[i].id for i in c["evidence"]}
        actual = {e["source_id"] for e in r.evidence.values()}
        verdict = r.claims[0]["status"] if r.claims else "NO VERDICT"
        good = verdict == c["expected"]
        correct += good
        conflict = bool(r.conflicts) == c.get("conflict", False)
        conflicts += conflict
        checked = 0
        for e in r.evidence.values():
            if e["source_id"] in expected_ids and any(
                s.id == e["source_id"]
                and any(
                    p.location == e["location"] and p.text == e["text"]
                    for p in s.passages
                )
                for s in corpus
            ):
                checked += 1
        links += len(r.evidence)
        valid += checked
        found += len(actual & expected_ids)
        expected += len(expected_ids)
        actual_citations += len(actual)
        if verdict in {"SUPPORTED", "CONTRADICTED"}:
            decisive += 1
            unsupported += not good or not bool(actual & expected_ids)
        if c.get("current") or c["id"] == "future-date":
            fresh += 1
            fresh_ok += good
        ok = good and actual == expected_ids and checked == len(r.evidence) and conflict
        completed += r.result.status == "completed"
        searches += r.diagnostics["search_calls"]
        tool_calls += r.diagnostics["tool_calls"]
        model_calls += r.result.usage["model_calls"]
        tokens += r.result.usage["input_tokens"] + r.result.usage["output_tokens"]
        results.append(
            {
                "id": c["id"],
                "expected": c["expected"],
                "actual": verdict,
                "pass": ok,
                "expected_sources": len(expected_ids),
                "cited_sources": len(actual),
                "conflict": bool(r.conflicts),
            }
        )
    n = len(results)
    return {
        "dataset": "oracle-synthetic-v1",
        "as_of": TODAY.isoformat(),
        "passed": sum(r["pass"] for r in results),
        "metrics": {
            "verdict_accuracy": ratio(correct, n),
            "citation_correctness": ratio(valid, links),
            "evidence_completeness": ratio(found, expected),
            "cited_source_precision": ratio(found, actual_citations),
            "unsupported_decisive_verdict_rate": ratio(unsupported, decisive),
            "decisive_verdicts": decisive,
            "conflict_classification_accuracy": ratio(conflicts, n),
            "current_case_accuracy": ratio(fresh_ok, fresh),
            "completed_status_rate": ratio(completed, n),
            "cases_returning_verdict": sum(
                r["actual"] != "NO VERDICT" for r in results
            ),
            "search_calls": searches,
            "tool_calls": tool_calls,
            "model_calls": model_calls,
            "tokens": tokens,
            "median_ms": round(statistics.median(times), 3),
            "max_ms": round(max(times), 3),
        },
        "cases": results,
    }


async def paired_baseline(gateway, model, limit=5):
    """Both arms get the same model, public synthetic records, date and one model call per case."""
    import asyncio

    if not 1 <= limit <= len(cases()):
        raise ValueError("Invalid paired benchmark size.")
    outcomes = []
    for c in cases()[:limit]:
        r, corpus = await run_case(c, gateway)
        evidence = [
            {
                "title": s.title,
                "access": s.access,
                "published": s.published,
                "event": s.event,
                "kind": s.category,
                "passages": [p.text for p in s.passages],
            }
            for s in corpus
        ]
        labels = [
            "SUPPORTED",
            "PARTIALLY SUPPORTED",
            "CONTRADICTED",
            "MISLEADING WITHOUT CONTEXT",
            "OUTDATED",
            "INSUFFICIENT EVIDENCE",
            "NOT VERIFIABLE",
        ]
        schema = {
            "type": "object",
            "properties": {"verdict": {"type": "string", "enum": labels}},
            "required": ["verdict"],
            "additionalProperties": False,
        }
        msg = [
            {
                "role": "system",
                "content": "As a general assistant, classify the claim from the supplied records. Return the verdict field.",
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "claim": c["claim"],
                        "current": c.get("current", False),
                        "today": TODAY.isoformat(),
                        "records": evidence,
                    }
                ),
            },
        ]
        async with asyncio.timeout(15):
            reply = await gateway.complete(ModelRequest(msg, schema, 256, model))
        actual = strict_json(reply.content)["verdict"]
        outcomes.append(
            {
                "id": c["id"],
                "expected": c["expected"],
                "oracle": r.claims[0]["status"],
                "generic": actual,
                "oracle_model_calls": r.result.usage["model_calls"],
                "generic_model_calls": 1,
                "oracle_reported_output_tokens": r.result.usage["output_tokens"]
                if r.result.usage["usage_reported_calls"]
                else None,
                "generic_reported_output_tokens": reply.output_tokens,
            }
        )
    return {
        "model": model,
        "equal_max_calls_per_arm": 1,
        "equal_max_output_tokens_per_arm": 256,
        "cases": outcomes,
        "oracle_accuracy": ratio(
            sum(x["oracle"] == x["expected"] for x in outcomes), len(outcomes)
        ),
        "generic_accuracy": ratio(
            sum(x["generic"] == x["expected"] for x in outcomes), len(outcomes)
        ),
    }
