"""Two explicitly public checks. Run only when an outbound network test is wanted."""

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle import ExecutionContext
from oracle.providers import Crossref, Filters
from oracle.records import now
from oracle.registry import REGISTRY
from oracle.workflow import research


async def main():
    record = {"recorded_utc": now()}
    try:
        rows = await Crossref().search("retrieval augmented generation", 1, Filters())
        record["crossref"] = [
            {"title": s.title, "url": s.uri, "access": s.access} for s in rows
        ]
    except Exception as exc:
        record["crossref_error"] = type(exc).__name__
    url = "https://www.rfc-editor.org/rfc/rfc8259.html"
    claim = "A JSON text is a serialized value."
    host = ExecutionContext(
        frozenset(REGISTRY), frozenset({"web_read"}), approved_urls=(url,)
    )
    req = {
        "protocol_version": "1.0",
        "task_id": "rfc-8259",
        "agent_id": "oracle",
        "query": claim,
        "objective": claim,
        "allowed_tools": list(REGISTRY),
        "max_model_calls": 0,
        "context": {"mode": "verify", "claims": [claim]},
    }
    report = await research(req, host)
    record["web"] = {
        "status": report.result.status,
        "url": url,
        "claim": claim,
        "verdict": report.claims[0]["status"] if report.claims else None,
        "evidence": report.evidence,
        "limitations": report.result.limitations,
        "elapsed_seconds": report.diagnostics["elapsed_seconds"],
    }
    print(json.dumps(record, ensure_ascii=True, indent=2))
    return int(not record.get("crossref") or record["web"]["verdict"] != "SUPPORTED")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
