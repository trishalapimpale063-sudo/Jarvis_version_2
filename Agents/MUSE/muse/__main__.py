"""Standalone, one-task command line. Host authority is derived solely from explicit options."""

import argparse
import asyncio
import importlib.util
import json
import os
import sys
import uuid
from importlib.resources import files
from pathlib import Path

from . import __version__, execute_task
from .assets import MAX_BYTES, MAX_FILES
from .briefs import MODE_TERMS
from .gateway import MockGateway, OllamaGateway, OpenAICompatibleGateway
from .registry import BRIEF, REGISTRY
from .schemas import ExecutionContext, strict_json
from .store import Store


def manifest():
    return strict_json(files("muse").joinpath("agent.json").read_text(encoding="utf8"))


def input_file(path, root, limit):
    path = Path(path)
    root = root.resolve(strict=True)
    resolved = (root / path).resolve(strict=True)
    if not resolved.is_relative_to(root) or not resolved.is_file() or ":" in str(resolved.relative_to(root)):
        raise ValueError("Select a regular file inside the authorized workspace.")
    with resolved.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Selected input exceeds the size limit.")
    return resolved.name, data


def health():
    return {
        "agent_id": "muse",
        "version": __version__,
        "protocol_version": "1.0",
        "python": sys.version.split()[0],
        "deterministic": "available",
        "raster_analysis": importlib.util.find_spec("PIL") is not None,
        "image_generation": "requires injected provider",
        "multimodal": "requires a declared vision gateway and host permission",
        "renderers": {
            "html_css": "static local export",
            "svg": "static flow export",
            "interactive_3d": "Offline WebGL preview for dimensioned primitives; static fallback available",
        },
        "gateway": "Explicit standalone provider or injected host gateway",
        "tools": len(REGISTRY),
    }


def arguments():
    p = argparse.ArgumentParser(description="MUSE creative design specialist")
    p.add_argument("--query")
    p.add_argument("--mode", choices=sorted(MODE_TERMS))
    p.add_argument("--workspace", type=Path, default=Path.cwd())
    p.add_argument("--input", type=Path, help="Authorized brief, task context, approved package or image")
    p.add_argument("--reference", type=Path, action="append", default=[])
    p.add_argument("--export", choices=["html", "scene-html", "css", "json", "svg", "md"])
    p.add_argument("--output-dir", type=Path, default=Path(".muse"))
    p.add_argument("--project", default="standalone")
    p.add_argument("--provider", choices=["ollama", "openai-compatible"])
    p.add_argument("--mock", action="store_true")
    p.add_argument("--allow-remote", action="store_true")
    p.add_argument("--health", action="store_true")
    p.add_argument("--diagnostics", action="store_true")
    p.add_argument("--list-tools", action="store_true")
    p.add_argument("--manifest", action="store_true")
    p.add_argument("--inspect", action="store_true")
    p.add_argument("--evaluate", action="store_true")
    p.add_argument("--tokens", action="store_true", help="Print only the generated design tokens")
    p.add_argument("--max-model-calls", type=int, default=2)
    p.add_argument("--deadline", type=float, default=60)
    return p


async def run(args):
    if args.health:
        return health()
    if args.list_tools:
        return [t.describe() for t in REGISTRY.values()]
    if args.manifest:
        return manifest()
    if args.evaluate:
        from .evaluation import evaluate

        return await evaluate()
    gateway = None
    if args.mock and args.provider:
        raise ValueError("Select either mock or one standalone provider.")
    if args.mock:
        gateway = MockGateway()
    elif args.provider == "ollama":
        gateway = OllamaGateway(timeout=10)
    elif args.provider:
        if not os.environ.get("MUSE_OPENAI_MODEL") or not os.environ.get("MUSE_OPENAI_BASE_URL"):
            raise ValueError("Set MUSE_OPENAI_BASE_URL and MUSE_OPENAI_MODEL for this provider.")
        gateway = OpenAICompatibleGateway(allow_remote=args.allow_remote, timeout=10)
    if args.diagnostics:
        diagnostic = {"provider": "unconfigured", "reachable": None}
        if gateway is not None:
            try:
                diagnostic = await gateway.diagnostics()
            except Exception:
                diagnostic = {"provider": args.provider, "reachable": False, "model_available": False}
        return {**health(), "model_provider": diagnostic}
    data = {}
    refs = {}
    paths = list(args.reference)
    if args.input:
        if args.input.suffix.lower() == ".json":
            _, raw = input_file(args.input, args.workspace, 100000)
            doc = strict_json(raw.decode("utf-8-sig"))
            if type(doc) is not dict:
                raise ValueError("Supply a JSON object.")
            if doc.get("schema_version") == "muse.design/1":
                data = {"approved": doc, "mode": "prototype"}
            elif set(doc) <= set(BRIEF["properties"]):
                data = {"brief": doc}
            else:
                data = doc
        else:
            paths.append(args.input)
    if len(paths) > MAX_FILES:
        raise ValueError("At most eight input images.")
    for path in paths:
        name, raw = input_file(path, args.workspace, MAX_BYTES)
        if name in refs:
            raise ValueError("Use unique file names within a task.")
        refs[name] = raw
    if refs and "references" not in data:
        data["references"] = list(refs)
    if args.mode:
        data["mode"] = args.mode
    if args.inspect:
        data = {"steps": [{"tool": "asset_inspector", "inputs": {"references": list(refs)}}]}
    if args.export:
        data["export"] = args.export
    if gateway is not None and not args.inspect:
        data["use_model"] = True
    query = (
        args.query
        or data.get("brief", {}).get("purpose")
        or (
            f"Prepare {data.get('mode', 'a creative design')} from the selected input."
            if args.input or refs
            else None
        )
    )
    if not query:
        raise ValueError("Supply --query or --input.")
    allowed = {name for name, s in REGISTRY.items() if s.permission is None}
    perms = set()
    if gateway:
        allowed.add("model_consult")
        perms.add("model_use")
    if refs:
        allowed.update(("asset_inspector", "svg_sanitizer"))
        perms.add("file_read")
    store = None
    if args.export:
        out = (args.workspace / args.output_dir).resolve()
        if not out.is_relative_to(args.workspace.resolve()):
            raise ValueError("Select an artifact directory inside the authorized workspace.")
        store = Store(out)
        allowed.add("prototype_exporter")
        perms.add("artifact_write")
    ctx = ExecutionContext(
        allowed_tools=frozenset(allowed),
        permissions=frozenset(perms),
        files=refs,
        project=args.project,
        artifact_store=store,
    )
    request = {
        "protocol_version": "1.0",
        "task_id": str(uuid.uuid4()),
        "agent_id": "muse",
        "query": query,
        "objective": query,
        "context": data,
        "allowed_tools": sorted(allowed),
        "deadline_seconds": args.deadline,
        "max_model_calls": args.max_model_calls,
    }
    result = (await execute_task(request, ctx, gateway)).to_dict()
    if args.tokens and result["status"] == "completed":
        return result["calculations"][0]["inputs"]["tokens"]
    return result


def main():
    try:
        result = asyncio.run(run(arguments().parse_args()))
        code = 0 if not isinstance(result, dict) or result.get("status", "completed") == "completed" else 2
    except (ValueError, OSError, TypeError, KeyError) as exc:
        result = {"status": "failed", "error": str(exc)}
        code = 2
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
