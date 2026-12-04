"""Separate human-labeled wording and reasoning challenge, scored including abstentions."""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oracle.evaluation import run_case


async def evaluate_challenge():
    cases = json.loads(
        Path(__file__).with_name("challenge.json").read_text(encoding="utf8")
    )
    rows = []
    for c in cases:
        report, _ = await run_case(c)
        actual = report.claims[0]["status"]
        rows.append(
            {
                "id": c["id"],
                "expected": c["expected"],
                "actual": actual,
                "match": actual == c["expected"],
            }
        )
    return {"correct": sum(r["match"] for r in rows), "total": len(rows), "cases": rows}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(evaluate_challenge()), indent=2))
