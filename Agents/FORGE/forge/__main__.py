"""One-shot JSON command line. No service, credential loading or automatic installation."""

import argparse
import asyncio
import json
import os
import sys
import uuid

from . import execute_task, health
from .contracts import REGISTRY
from .gateway import MockGateway, OpenAICompatibleGateway
from .isolation import DockerUnittest
from .schemas import ExecutionContext, TaskError, strict_json


async def dispatch(a):
    if a.health:
        return health(), 0
    if a.list_tools:
        return [t.describe() for t in REGISTRY.values()], 0
    if a.evaluate:
        from .evaluation import evaluate_suite

        report = await evaluate_suite()
        return report, int(report["failed"] > 0)
    gateway = None
    if a.mock:
        gateway = MockGateway()
    elif a.provider == "openai":
        if not os.getenv("FORGE_OPENAI_MODEL"):
            if a.diagnostics:
                return {
                    "configured": False,
                    "model": "unset",
                    "message": "Set FORGE_OPENAI_MODEL for this endpoint.",
                }, 2
        else:
            gateway = OpenAICompatibleGateway(allow_remote=a.allow_remote)
    if a.diagnostics:
        if isinstance(gateway, OpenAICompatibleGateway):
            return await gateway.diagnostics(), 0
        return {
            "provider": "mock" if a.mock else "deterministic",
            "ready": True,
            "network_used": False,
        }, 0
    tools = {n for n, t in REGISTRY.items() if t.effect == "read"}
    permissions = {"file_read", "knowledge_read"}
    if a.mode in {"verify", "implement"}:
        tools.add("verify")
        permissions.add("test_run")
    if a.mode == "implement":
        if not a.approve or not a.state_dir:
            raise ValueError("Implementation requires --approve and --state-dir.")
        tools.update({"apply_patch", "rollback"})
        permissions.add("file_write")
    runner = None
    if a.image:
        if not a.reviewed_snapshot:
            raise ValueError("A Docker run requires --reviewed-snapshot.")
        runner = DockerUnittest(a.image)
        tools.add("isolated_tests")
    if gateway:
        permissions.add("model_use")
    if a.request:
        raw = sys.stdin.buffer.read(100001)
        if len(raw) > 100000:
            raise ValueError("Request exceeds the protocol size limit.")
        req = strict_json(raw)
    else:
        ctx = {}
        if a.edit_json:
            ctx["edit"] = strict_json(a.edit_json)
        if a.checkpoint:
            ctx["checkpoint"] = a.checkpoint
        if a.cases_json:
            ctx["cases"] = strict_json(a.cases_json)
        if a.model_path:
            ctx["model_path"] = a.model_path
        if a.tool or a.image:
            name = a.tool or "isolated_tests"
            inputs = {k: ctx[k] for k in REGISTRY[name].fields if k in ctx}
            if a.path and "path" in REGISTRY[name].fields:
                inputs["path"] = a.path
            ctx["steps"] = [{"tool": name, "inputs": inputs}]
        if a.mock or a.provider:
            ctx["use_model"] = True
        query = a.query or "Inspect the project"
        req = {
            "protocol_version": "1.0",
            "task_id": uuid.uuid4().hex,
            "agent_id": "forge",
            "query": query,
            "objective": query,
            "context": ctx,
            "allowed_tools": sorted(tools),
            "max_model_calls": 2,
            "deadline_seconds": a.deadline,
            "max_output_tokens": 1500,
        }
    host = ExecutionContext(
        workspace=a.workspace,
        mode=a.mode,
        allowed_tools=frozenset(tools),
        permissions=frozenset(permissions),
        state_dir=a.state_dir,
        approval=a.approve,
        isolated_runner=runner,
        reviewed_snapshot=a.reviewed_snapshot,
    )
    result = await execute_task(req, host, gateway)
    return result.to_dict(), {
        "completed": 0,
        "partial": 1,
        "failed": 2,
        "blocked": 3,
        "cancelled": 4,
        "needs_clarification": 2,
    }[result.status]


def main():
    p = argparse.ArgumentParser(prog="forge-agent", description="JARVIS software engineering specialist")
    p.add_argument("--workspace", default=".")
    p.add_argument("--query")
    p.add_argument("--request", choices=["-"], help="Read a v1 JSON envelope from stdin")
    p.add_argument("--mode", choices=["analyze", "propose", "implement", "verify"], default="analyze")
    p.add_argument("--tool", choices=sorted(REGISTRY))
    p.add_argument("--path")
    p.add_argument("--edit-json")
    p.add_argument("--cases-json")
    p.add_argument("--checkpoint")
    p.add_argument("--approve", help="Exact reviewed patch or rollback ID")
    p.add_argument("--state-dir", help="Private checkpoint directory outside the target project")
    p.add_argument("--deadline", type=float, default=60)
    p.add_argument("--health", action="store_true")
    p.add_argument("--list-tools", action="store_true")
    p.add_argument("--evaluate", action="store_true")
    providers = p.add_mutually_exclusive_group()
    providers.add_argument("--mock", action="store_true")
    providers.add_argument("--provider", choices=["openai"])
    p.add_argument("--allow-remote", action="store_true")
    p.add_argument(
        "--model-path", help="Allow a short excerpt from this specific source file to reach the gateway"
    )
    p.add_argument("--diagnostics", action="store_true")
    p.add_argument("--image", help="Already installed Docker Python image pinned by digest")
    p.add_argument("--reviewed-snapshot")
    p.add_argument("--json", action="store_true", help="JSON is the default output format")
    a = p.parse_args()
    try:
        result, code = asyncio.run(dispatch(a))
    except (ValueError, TypeError, OSError, TaskError) as e:
        result, code = {"status": "blocked", "error": str(e)}, 3
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
