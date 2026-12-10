"""Command-line interface for standalone development (analysis only).

    python -m nexus --query "Compare three software architectures" --mode decision
    python -m nexus --mode review --input reports.json --json
    python -m nexus --mock --query "Test strategic reasoning workflow"
    python -m nexus --health | --list-tools | --diagnostics ollama | --interactive | --eval
    python -m nexus --request -      (one protocol-1.0 request on stdin, result JSON on stdout)
"""

import argparse
import asyncio
import json
import sys
import uuid
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from pathlib import Path
from typing import Any

from . import __version__, knowledge
from .agent import execute_task
from .gateway import MockGateway, OllamaGateway, OpenAICompatibleGateway
from .registry import REGISTRY
from .schemas import ExecutionContext, strict_json

DEFAULT_QUERIES = {
    "review": "Review the supplied specialist reports and identify unsupported or conflicting conclusions",
    "scenarios": "Compare the options across the supplied scenarios",
    "decision": "Compare the supplied options",
    "standard": "Compare the supplied options",
    "resources": "Allocate the available resources across the supplied options",
    "devils_advocate": "Challenge the supplied proposal",
    "first_principles": "Analyse the supplied problem from first principles",
}


def manifest() -> dict:
    return json.loads(files("nexus").joinpath("agent.json").read_text(encoding="utf8"))


def health() -> tuple[bool, dict]:
    report: dict[str, Any] = {}
    ok = True
    try:
        m = manifest()
        report["manifest"] = "ok"
        checks = {
            "agent_id": m["agent_id"] == "nexus",
            "protocol_version": m["protocol_version"] == "1.0",
            "version": m["agent_version"] == __version__,
            "tools_match_registry": sorted(m["available_tools"]) == sorted(REGISTRY),
            "entry_point": m["entry_point"] == "nexus:execute_task",
        }
        root = Path(__file__).resolve().parents[1] / "agent.json"
        if root.is_file():
            checks["root_manifest_identical"] = json.loads(root.read_text(encoding="utf8")) == m
        report["checks"] = checks
        ok = all(checks.values())
    except (OSError, ValueError, KeyError) as exc:
        report["manifest"] = f"error: {exc}"
        ok = False
    try:
        report["jsonschema"] = version("jsonschema")
    except PackageNotFoundError:
        report["jsonschema"] = "missing"
        ok = False
    report["knowledge_notes"] = len(knowledge.notes())
    report["tools"] = len(REGISTRY)
    report["python"] = sys.version.split()[0]
    return ok, report


def gateway_for(args: argparse.Namespace) -> Any:
    if args.mock:
        return MockGateway()
    if args.provider == "ollama":
        return OllamaGateway(model=args.model)
    if args.provider == "openai":
        return OpenAICompatibleGateway(model=args.model, allow_remote=args.allow_remote)
    return None


def host_for(args: argparse.Namespace, gateway: Any) -> ExecutionContext:
    perms = {"model_use"} if gateway is not None else set()
    if args.reasoning_model:
        perms.add("deep_reasoning")
    return ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset(perms), model=args.model, reasoning_model=args.reasoning_model, model_timeout=args.model_timeout)


def build_request(args: argparse.Namespace, query: str) -> dict:
    context: dict[str, Any] = {}
    if args.input:
        data = strict_json(Path(args.input).read_text(encoding="utf8"))
        if isinstance(data, list):
            data = {"reports": data}
        if not isinstance(data, dict):
            raise SystemExit("--input must contain a JSON object or a list of reports.")
        context.update(data)
    if args.context:
        extra = strict_json(args.context)
        if not isinstance(extra, dict):
            raise SystemExit("--context must be a JSON object.")
        context.update(extra)
    if args.mode:
        context["mode"] = args.mode
    if args.depth:
        context["depth"] = args.depth
    if args.mock or args.use_model:
        context["use_model"] = True
    return {
        "protocol_version": "1.0",
        "task_id": f"cli-{uuid.uuid4().hex[:12]}",
        "agent_id": "nexus",
        "query": query,
        "objective": args.objective or query,
        "context": context,
        "constraints": [],
        "allowed_tools": sorted(REGISTRY),
        "deadline_seconds": args.deadline,
        "max_model_calls": args.max_model_calls,
        "max_output_tokens": args.max_output_tokens,
    }


def render(result: dict) -> str:
    lines = [f"NEXUS — status: {result['status']}", f"Summary: {result['summary']}", ""]
    if result["findings"]:
        lines.append("Findings:")
        lines += [f"  {i}. {f['text']}" for i, f in enumerate(result["findings"], 1)]
    if result["calculations"]:
        lines.append("Calculations:")
        lines += [f"  {c['name']} = {c['value']} {c['unit']} ({c['basis']})" for c in result["calculations"]]
    if result["risks"]:
        lines.append("Risks:")
        lines += [f"  - {r}" for r in result["risks"]]
    if result["suggested_next_steps"]:
        lines.append("Next steps:")
        lines += [f"  - [{s['type']}{' → ' + s['agent_id'].upper() if s.get('agent_id') else ''}] {s['objective']}" for s in result["suggested_next_steps"]]
    if result["limitations"]:
        lines.append("Limitations:")
        lines += [f"  - {x}" for x in result["limitations"]]
    if result["errors"]:
        lines.append("Errors: " + "; ".join(f"{e['code']}: {e['message']}" for e in result["errors"]))
    u = result["usage"]
    lines.append(f"Usage: model calls {u['model_calls']}, tokens in/out {u['input_tokens']}/{u['output_tokens']}, tools {len(u['tools'])}, {u.get('elapsed_ms', 0)} ms")
    return "\n".join(lines)


async def run_once(args: argparse.Namespace, query: str) -> dict:
    gateway = gateway_for(args)
    result = await execute_task(build_request(args, query), host_for(args, gateway), gateway)
    return result.to_dict()


def _utf8_streams() -> None:
    """Results contain characters such as '→'. On Windows a redirected stream defaults to the ANSI code page (cp1252),
    which cannot encode them and crashed the CLI. Protocol 1.0 JSON is UTF-8, so read and write UTF-8 everywhere."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (getattr(stream, "encoding", "") or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _utf8_streams()
    ap = argparse.ArgumentParser(prog="nexus", description="NEXUS strategic reasoning specialist (analysis only).")
    ap.add_argument("--query", "-q")
    ap.add_argument("--objective")
    ap.add_argument("--mode", help="quick, standard (alias decision), deep, review, devils_advocate, scenarios, first_principles (alias first-principles), resources")
    ap.add_argument("--depth", choices=["quick", "standard", "deep"])
    ap.add_argument("--input", help="JSON file merged into request.context (a list is treated as specialist reports)")
    ap.add_argument("--context", help="Inline JSON object merged into request.context")
    ap.add_argument("--json", action="store_true", help="Print the protocol 1.0 result JSON")
    ap.add_argument("--mock", action="store_true", help="Use the deterministic mock gateway (no credentials)")
    ap.add_argument("--use-model", action="store_true", help="Allow model assistance with --provider")
    ap.add_argument("--provider", choices=["ollama", "openai"])
    ap.add_argument("--model")
    ap.add_argument("--reasoning-model", help="Stronger model for deep mode (grants deep_reasoning)")
    ap.add_argument("--allow-remote", action="store_true", help="Permit a remote (possibly paid) OpenAI-compatible endpoint")
    ap.add_argument("--deadline", type=float, default=60)
    ap.add_argument("--max-model-calls", type=int, default=3)
    ap.add_argument("--max-output-tokens", type=int, default=3000)
    ap.add_argument("--model-timeout", type=float, default=45)
    ap.add_argument("--request", help="Read one protocol-1.0 request JSON from a file or '-' for stdin")
    ap.add_argument("--health", action="store_true")
    ap.add_argument("--list-tools", action="store_true")
    ap.add_argument("--diagnostics", choices=["ollama", "openai"])
    ap.add_argument("--interactive", action="store_true")
    ap.add_argument("--eval", action="store_true", help="Run the evaluation suite (source checkout only)")
    args = ap.parse_args(argv)

    if args.health:
        ok, report = health()
        print(json.dumps({"healthy": ok, **report}, indent=2))
        return 0 if ok else 1
    if args.list_tools:
        print(json.dumps([REGISTRY[k].describe() for k in sorted(REGISTRY)] if args.json else sorted(REGISTRY), indent=2))
        return 0
    if args.diagnostics:
        try:
            gw = OllamaGateway(model=args.model) if args.diagnostics == "ollama" else OpenAICompatibleGateway(model=args.model, allow_remote=args.allow_remote)
            print(json.dumps(asyncio.run(gw.diagnostics()), indent=2))
            return 0
        except Exception as exc:  # diagnostics must report, not crash
            print(json.dumps({"provider": args.diagnostics, "reachable": False, "error": f"{type(exc).__name__}: {exc}"[:300]}, indent=2))
            return 2
    if args.eval:
        root = Path(__file__).resolve().parents[1]
        if not (root / "evaluations" / "run.py").is_file():
            print("The evaluation suite ships with the source checkout (evaluations/run.py).")
            return 2
        sys.path.insert(0, str(root))
        from evaluations.run import main as run_eval

        return run_eval([])
    if args.request:
        raw = sys.stdin.read() if args.request == "-" else Path(args.request).read_text(encoding="utf8")
        gateway = gateway_for(args)
        result = asyncio.run(execute_task(strict_json(raw), host_for(args, gateway), gateway))
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
        return 0
    if args.interactive:
        print("NEXUS interactive (analysis only). Type a question, ':mode <name>' to set a mode, ':quit' to exit.")
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            if line in {":quit", ":q", "exit"}:
                break
            if line.startswith(":mode"):
                args.mode = line.split(maxsplit=1)[1] if " " in line else None
                print(f"mode = {args.mode}")
                continue
            out = asyncio.run(run_once(args, line))
            print(json.dumps(out, indent=2, ensure_ascii=False) if args.json else render(out), flush=True)
        return 0
    if not args.query and (args.input or args.context):
        args.query = DEFAULT_QUERIES.get((args.mode or "").replace("-", "_"), "Analyse the supplied decision data")
    if not args.query:
        ap.error("--query is required unless --input or --context supplies the data (or use --health, --list-tools, --diagnostics, --request, --interactive, --eval)")
    out = asyncio.run(run_once(args, args.query))
    print(json.dumps(out, indent=2, ensure_ascii=False) if args.json else render(out))
    return 0 if out["status"] in {"completed", "partial", "needs_clarification", "blocked"} else 1


if __name__ == "__main__":
    sys.exit(main())
