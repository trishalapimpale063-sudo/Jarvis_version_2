"""Standalone development CLI: single queries, interactive mode, JSON protocol I/O and diagnostics.

The CLI is a thin client of titan.execute_task; it holds no analytical logic.
"""

import argparse
import asyncio
import json
import sys
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from pathlib import Path
from typing import Any
from uuid import uuid4

from . import __version__, execute_task
from .schemas import AgentResult, ExecutionContext, strict_json

MAX_INPUT = 100_000


def health() -> dict:
    from . import knowledge
    from .tools.registry import REGISTRY

    manifest = strict_json(files("titan").joinpath("agent.json").read_text(encoding="utf8"))
    deps = {}
    for pkg in ("jsonschema",):
        try:
            deps[pkg] = version(pkg)
        except PackageNotFoundError:
            deps[pkg] = None
    kb = knowledge.diagnostics()
    return {
        "agent_id": "titan",
        "version": __version__,
        "protocol_version": "1.0",
        "healthy": set(REGISTRY) == set(manifest["available_tools"]) and __version__ == manifest["agent_version"] and kb["notes"] > 0 and all(deps.values()),
        "python": sys.version.split()[0],
        "dependencies": deps,
        "tools": len(REGISTRY),
        "knowledge_notes": kb["notes"],
    }


def read_bounded(stream: Any, maximum: int) -> bytes:
    data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("Input exceeds the size limit.")
    return data


def load_json(path: str) -> Any:
    with Path(path).open("rb") as f:
        return strict_json(read_bounded(f, MAX_INPUT).decode("utf-8-sig"))


def snapshots(grants: list[str]) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    for grant in grants:
        name, sep, path = grant.partition("=")
        if not sep or not name or name in out:
            raise ValueError("Use one unique ID=PATH per file.")
        with Path(path).open("rb") as stream:
            out[name] = read_bounded(stream, 2_000_000)
    return out


def emit(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False))


def gateway_for(args: argparse.Namespace) -> Any:
    from .gateway import MockGateway, OllamaGateway, OpenAICompatibleGateway

    if args.mode == "ollama":
        return OllamaGateway(args.model)
    if args.mode == "openai":
        return OpenAICompatibleGateway(model=args.model, allow_remote=args.allow_remote)
    return MockGateway()


def human(result: AgentResult) -> None:
    print(f"[{result.status}] {result.summary}")
    for row in result.findings:
        text = row["text"]
        if text.split("] ", 1)[-1] != result.summary:
            print("- " + text)
    for c in result.calculations:
        print(f"= {c['name']} = {c['value']} {c['unit']} ({c['basis']}; {c['formula']})")
    for name in ("assumptions", "risks", "limitations"):
        for detail in getattr(result, name):
            print(f"{name.title()}: {detail}")
    for v in result.verification:
        if v["status"] != "passed":
            print(f"Check {v['status']}: {v['check']} — {v['detail']}")
    for s in result.suggested_next_steps:
        who = s.get("agent_id", "").upper() or s["type"].replace("_", " ")
        print(f"Next ({who}): {s['objective']}")
    for s in result.sources:
        print(f"[{s['id']}] {s['name']}" + (f" {s['url']}" if s["url"] else ""))
    u = result.usage
    print(f"Usage: {u['model_calls']} model call(s), {u['input_tokens']}+{u['output_tokens']} tokens, tools {u['tools']}, {u['elapsed_ms']} ms")


async def run(args: argparse.Namespace) -> int:
    from .tools.registry import REGISTRY

    if args.health:
        state = health()
        emit(state)
        return 0 if state["healthy"] else 1
    if args.list_tools:
        emit([spec.describe() for spec in REGISTRY.values()])
        return 0
    if args.kb_diagnostics:
        from . import knowledge

        emit(knowledge.diagnostics())
        return 0
    if args.evaluate:
        from evaluations.run import main as evaluate

        return await evaluate(write=False)
    if args.diagnostics:
        if args.mode == "mock":
            emit({"provider": "mock", "available": True, "external_calls": 0})
            return 0
        try:
            state = await gateway_for(args).diagnostics()
        except Exception as exc:
            state = {"reachable": False, "message": f"{args.mode} diagnostics did not complete ({type(exc).__name__}). Check the service, port, model and environment variables."}
        emit({"provider": args.mode, **state})
        return 0 if state.get("model_available") else 1
    docs = snapshots(args.file)
    tools = set(REGISTRY) if args.grant is None else set(args.grant)
    permissions = {"research_read"}  # The CLI has no research adapter; granting lets TITAN report that explicitly.
    if docs:
        permissions.add("file_read")
    if args.use_model or args.mode != "mock":
        permissions.add("model_use")
    ctx = ExecutionContext(frozenset(tools), frozenset(permissions), docs, model=args.model, model_timeout=args.model_timeout)
    gateway = gateway_for(args)
    brief = load_json(args.brief) if args.brief else None
    evidence = load_json(args.evidence) if args.evidence else None

    async def one(req: dict) -> int:
        result = await execute_task(req, ctx, gateway)
        if args.json or args.request:
            emit(result.to_dict())
        else:
            human(result)
        return 0 if result.status == "completed" else 2

    if args.request:
        if args.request == "-":
            data = read_bounded(sys.stdin.buffer, MAX_INPUT)
        else:
            with Path(args.request).open("rb") as f:
                data = read_bounded(f, MAX_INPUT)
        return await one(strict_json(data.decode("utf-8-sig")))

    def payload(q: str) -> dict:
        context: dict = {"use_model": args.mode != "mock" or args.use_model}
        if brief is not None:
            context["brief"] = brief
        if evidence is not None:
            context["evidence"] = evidence
        if args.depth:
            context["depth"] = args.depth
        if args.report:
            context["report"] = True
        return {
            "protocol_version": "1.0",
            "task_id": uuid4().hex,
            "agent_id": "titan",
            "query": q,
            "objective": q,
            "allowed_tools": sorted(tools),
            "context": context,
            "max_model_calls": args.max_model_calls,
        }

    if args.query:
        return await one(payload(args.query))
    while True:
        try:
            q = input("TITAN> ").strip()
        except EOFError:
            return 0
        if q.lower() in {"exit", "quit"}:
            return 0
        if q:
            await one(payload(q))


def main() -> None:
    p = argparse.ArgumentParser(prog="titan", description=__doc__)
    group = p.add_mutually_exclusive_group()
    for name in ("health", "list-tools", "diagnostics", "kb-diagnostics", "evaluate", "interactive"):
        group.add_argument("--" + name, action="store_true")
    group.add_argument("--query")
    group.add_argument("--request", help="Protocol v1 JSON file or - for stdin. Always emits JSON.")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--mode", choices=["mock", "ollama", "openai"], default="mock")
    mode.add_argument("--mock", dest="mode", action="store_const", const="mock")
    p.add_argument("--model", help="Model name for the selected provider.")
    p.add_argument("--allow-remote", action="store_true", help="Permit a non-loopback OpenAI-compatible endpoint (may incur cost).")
    p.add_argument("--use-model", action="store_true", help="Exercise the model synthesis path (mock fixtures in mock mode).")
    p.add_argument("--model-timeout", type=float, default=30)
    p.add_argument("--max-model-calls", type=int, default=3)
    p.add_argument("--depth", choices=["quick", "standard", "deep"])
    p.add_argument("--report", action="store_true", help="Append a Markdown report finding.")
    p.add_argument("--json", action="store_true")
    p.add_argument("--brief", metavar="PATH", help="JSON business brief (see reports/API_REQUIREMENTS.md).")
    p.add_argument("--evidence", metavar="PATH", help="JSON list of evidence documents.")
    p.add_argument("--file", action="append", default=[], metavar="ID=PATH")
    p.add_argument("--grant", action="append", help="Limit host tool grants. Repeat as needed.")
    args = p.parse_args()
    try:
        code = asyncio.run(run(args))
    except KeyboardInterrupt:
        code = 130
    except (ValueError, OSError, RecursionError) as exc:
        result = AgentResult("invalid-request", summary=f"Invalid CLI input, file or configuration ({type(exc).__name__}).")
        result.errors.append({"code": "cli_input", "message": result.summary})
        emit(result.to_dict())
        code = 2
    raise SystemExit(code)


if __name__ == "__main__":
    main()
