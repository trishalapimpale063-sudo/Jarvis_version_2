"""Paired local-model comparison, requiring explicit loopback model selection."""

import argparse
import asyncio
import json
import time

from muse import execute_task
from muse.evaluation import host, request
from muse.gateway import ModelRequest, OllamaGateway


async def compare(model):
    gateway = OllamaGateway(model=model, timeout=55, num_ctx=4096)
    diagnostic = await gateway.diagnostics()
    if not diagnostic["model_available"]:
        raise ValueError("Select an installed model. This runner does not download models.")
    brief = {
        "purpose": "Help evening visitors plan a museum visit",
        "audience": "Evening visitors",
        "primary": "#365545",
        "requirements": ["Expose closing time before ticket selection"],
        "pages": ["Visit", "Exhibit", "Tickets"],
    }
    query = "Design the museum website described in the supplied brief."
    context = {"brief": brief, "mode": "website", "use_model": True}
    results = {}
    start = time.perf_counter()
    try:
        generic = await gateway.complete(
            ModelRequest(
                [
                    {
                        "role": "system",
                        "content": "Design this website. Return JSON with pages (an array of screen names), primary (hex color), requirements (array of strings), and responsive (array of breakpoint specifications).",
                    },
                    {"role": "user", "content": json.dumps({"query": query, "brief": brief})},
                ],
                {},
                500,
                model,
            )
        )
        obj = json.loads(
            generic.content.strip().removeprefix("\x60\x60\x60json").removesuffix("\x60\x60\x60")
        )
        results["generic"] = {
            "pages_in_requested_order": obj.get("pages") == brief["pages"],
            "primary_preserved": str(obj.get("primary", "")).upper() == brief["primary"],
            "requirement_preserved": brief["requirements"][0] in obj.get("requirements", []),
            "responsive_specified": bool(obj.get("responsive")),
            "input_tokens": generic.input_tokens,
            "output_tokens": generic.output_tokens,
            "reply": generic.content,
        }
    except Exception as exc:
        results["generic"] = {
            "status": "FAILED",
            "detail": type(exc).__name__,
            "reply": getattr(locals().get("generic"), "content", None),
        }
    results["generic"]["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 2)
    out = await execute_task(
        request(context, query, max_model_calls=1, max_output_tokens=500, deadline_seconds=60),
        host(permissions=frozenset({"model_use"}), model=model, model_timeout=55),
        gateway,
    )
    d = out.calculations[0]["inputs"] if out.calculations else {}
    results["muse"] = {
        "status": out.status,
        "errors": out.errors,
        "usage": out.usage,
        "pages_in_requested_order": [p["title"] for p in d.get("layout", {}).get("pages", [])]
        == brief["pages"],
        "primary_preserved": d.get("tokens", {}).get("color", {}).get("primary") == brief["primary"],
        "requirement_preserved": brief["requirements"][0] in d.get("brief", {}).get("requirements", []),
        "responsive_specified": bool(d.get("layout", {}).get("responsive")),
        "advice": d.get("model_direction"),
    }
    return {
        "model": model,
        "brief": brief,
        "limit_per_arm": 500,
        "runs_per_arm": 1,
        "results": results,
        "interpretation": "One task and one run per arm. Deterministic code contributes to MUSE's mechanical coverage. No aesthetic score assigned.",
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    print(json.dumps(asyncio.run(compare(p.parse_args().model)), indent=2))
