"""Paired low-cost model benchmark. Run only against an explicitly selected endpoint."""

import argparse
import asyncio
import json
import time
from athena import ExecutionContext, execute_task
from athena.gateway import ModelRequest, OllamaGateway, OpenAICompatibleGateway
from athena.registry import REGISTRY

CASES = [
    ("What is 7/8 + 1/4?", "7/8+1/4", "9/8"),
    ("What is the derivative of 3*x^3 with respect to x?", "Differentiate 3*x^3", "9*x**2"),
    ("What is the determinant of [[2,1],[1,2]]?", None, "3"),
]


async def run(gateway, model):
    from athena.mathematics import parse

    rows = []
    for i, (q, query, key) in enumerate(CASES):
        system = "Return JSON with one string named answer, containing only a mathematical expression with explicit multiplication."
        start = time.perf_counter()
        async with asyncio.timeout(30):
            reply = await gateway.complete(
                ModelRequest(
                    [{"role": "system", "content": system}, {"role": "user", "content": q}],
                    {
                        "type": "object",
                        "properties": {"answer": {"type": "string"}},
                        "required": ["answer"],
                        "additionalProperties": False,
                    },
                    128,
                    model,
                )
            )
        ms = (time.perf_counter() - start) * 1000

        def score(value):
            try:
                return (parse(value).value - parse(key).value).simplify() == 0
            except (ValueError, SyntaxError, TypeError):
                return False

        try:
            baseline = score(json.loads(reply.content)["answer"])
        except (KeyError, ValueError, TypeError):
            baseline = False
        # Both arms receive exactly the same question and no external references.
        context = {}
        req = dict(
            protocol_version="1.0",
            agent_id="athena",
            task_id=f"pair-{i}",
            query=q,
            objective=q,
            context=context,
            allowed_tools=list(REGISTRY),
        )
        result = await execute_task(
            req,
            ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions={"model_use"}, model=model),
            gateway,
        )
        rows.append(
            dict(
                question=q,
                baseline_correct=baseline,
                baseline_ms=round(ms, 2),
                baseline_tokens=[reply.input_tokens, reply.output_tokens],
                athena_correct=bool(result.calculations and score(result.calculations[0]["inputs"]["value"])),
                athena_usage=result.usage,
            )
        )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--provider", choices=["ollama", "compatible"], required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--allow-remote", action="store_true")
    a = p.parse_args()
    gw = (
        OllamaGateway(a.model)
        if a.provider == "ollama"
        else OpenAICompatibleGateway(model=a.model, allow_remote=a.allow_remote)
    )
    print(json.dumps(asyncio.run(run(gw, a.model)), indent=2))
