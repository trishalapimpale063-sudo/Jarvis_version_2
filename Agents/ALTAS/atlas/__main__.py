"""Console, JSON stdin process interface and loopback diagnostics."""

import argparse
import asyncio
import json
import sys
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from . import __version__, execute_task
from .gateway import MockGateway, OllamaGateway
from .schemas import AgentResult, ExecutionContext, strict_json
from .tools.documents import MAX_BYTES
from .tools.registry import REGISTRY


def health():
    manifest = strict_json(files("atlas").joinpath("agent.json").read_text(encoding="utf8"))
    deps = {}
    for pkg in ("jsonschema", "httpx", "openpyxl", "defusedxml", "pypdf"):
        try:
            deps[pkg] = version(pkg)
        except PackageNotFoundError:
            deps[pkg] = None
    return {
        "agent_id": "atlas",
        "version": __version__,
        "protocol_version": "1.0",
        "healthy": set(REGISTRY) == set(manifest["available_tools"])
        and __version__ == manifest["agent_version"],
        "python": sys.version.split()[0],
        "dependencies": deps,
        "tools": len(REGISTRY),
    }


def read_bounded(stream, maximum):
    data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("Input exceeds the size limit.")
    return data


def snapshots(grants):
    out = {}
    for grant in grants:
        name, sep, path = grant.partition("=")
        if not sep or not name or name in out:
            raise ValueError("Use one unique ID=PATH per file.")
        with Path(path).open("rb") as stream:
            out[name] = read_bounded(stream, MAX_BYTES)
    return out


def emit(data):
    print(json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False))


async def run(args):
    if args.health:
        state = health()
        emit(state)
        return 0 if state["healthy"] else 1
    if args.list_tools:
        emit([spec.describe() for spec in REGISTRY.values()])
        return 0
    if args.diagnostics:
        if args.mode == "ollama":
            try:
                state = await OllamaGateway(args.model, timeout=3).diagnostics()
            except Exception:
                state = {
                    "reachable": False,
                    "message": "The loopback Ollama diagnostics did not complete. Check the extra, port and local service.",
                }
            emit({"provider": "ollama", **state})
            return 0 if state.get("model_available") else 1
        emit({"provider": "mock", "available": True, "external_calls": 0})
        return 0
    permissions = set()
    docs = snapshots(args.file)
    tools = set(REGISTRY) if args.grant is None else set(args.grant)
    if docs:
        permissions.add("file_read")
    if args.mode in ("ollama", "mock"):
        permissions.add("model_use")
    # CLI has no live data adapter. Authorize the lookup to report this explicitly.
    permissions.add("research_read")
    ctx = ExecutionContext(frozenset(tools), frozenset(permissions), docs, model=args.model)
    gateway = OllamaGateway(args.model) if args.mode == "ollama" else MockGateway()

    async def one(req):
        result = await execute_task(req, ctx, gateway)
        if args.json or args.request:
            emit(result.to_dict())
        else:
            print(f"[{result.status}] {result.summary}")
            for row in result.findings:
                if row["text"] != result.summary:
                    print(row["text"])
            for c in result.calculations:
                print(f"{c['name']} = {c['value']} {c['unit']} ({c['basis']})")
            for name in ("assumptions", "risks", "limitations"):
                for detail in getattr(result, name):
                    print(f"{name.title()}: {detail}")
            for s in result.sources:
                print(f"[{s['id']}] {s['name']}" + (" " + s["url"] if s["url"] else ""))
        return 0 if result.status == "completed" else 2

    if args.request:
        if args.request == "-":
            data = read_bounded(sys.stdin.buffer, 100000)
        else:
            with Path(args.request).open("rb") as f:
                data = read_bounded(f, 100000)
        return await one(strict_json(data.decode("utf-8-sig")))

    def payload(q):
        return {
            "protocol_version": "1.0",
            "task_id": uuid4().hex,
            "agent_id": "atlas",
            "query": q,
            "objective": q,
            "allowed_tools": sorted(tools),
            "context": {"use_model": args.mode == "ollama" or args.use_model},
        }

    if args.query:
        return await one(payload(args.query))
    while True:
        try:
            q = input("ATLAS> ").strip()
        except EOFError:
            return 0
        if q.lower() in {"exit", "quit"}:
            return 0
        if q:
            await one(payload(q))


def main():
    p = argparse.ArgumentParser(prog="atlas", description=__doc__)
    group = p.add_mutually_exclusive_group()
    for name in ("health", "list-tools", "diagnostics", "interactive"):
        group.add_argument("--" + name, action="store_true")
    group.add_argument("--query")
    group.add_argument("--request", help="Protocol v1 JSON file or - for stdin. Always emits JSON.")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--mode", choices=["mock", "ollama"], default="mock")
    mode.add_argument("--mock", dest="mode", action="store_const", const="mock")
    p.add_argument("--model", help="Installed local Ollama model name.")
    p.add_argument(
        "--use-model",
        action="store_true",
        help="Exercise model evidence selection for educational queries.",
    )
    p.add_argument("--json", action="store_true")
    p.add_argument("--file", action="append", default=[], metavar="ID=PATH")
    p.add_argument(
        "--grant",
        choices=sorted(REGISTRY),
        action="append",
        help="Limit host tool grants. Repeat as needed.",
    )
    args = p.parse_args()
    try:
        code = asyncio.run(run(args))
    except KeyboardInterrupt:
        code = 130
    except (ValueError, OSError, RecursionError):
        result = AgentResult("invalid-request", summary="Invalid CLI input, file or configuration.")
        result.errors.append({"code": "cli_input", "message": result.summary})
        emit(result.to_dict())
        code = 2
    raise SystemExit(code)


if __name__ == "__main__":
    main()
