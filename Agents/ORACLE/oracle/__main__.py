"""Lightweight CLI. All online services and file access are explicit choices."""

import argparse
import asyncio
import json
import os
import sys
import uuid
from importlib import resources, util

from . import ExecutionContext, __version__
from .documents import snapshots
from .gateway import MockGateway, OpenAICompatibleGateway
from .planner import MODES
from .providers import Crossref, MockProvider, failure_status
from .registry import REGISTRY
from .wiki import Wikipedia
from .workflow import research


def parser():
    p = argparse.ArgumentParser(
        prog="oracle-research",
        description="Collect and verify cited research evidence.",
    )
    p.add_argument("--query")
    p.add_argument("--interactive", action="store_true")
    p.add_argument("--mode", choices=MODES)
    p.add_argument(
        "--workspace", help="Read supported files in this approved directory"
    )
    p.add_argument(
        "--url", action="append", default=[], help="Read an approved public URL"
    )
    p.add_argument(
        "--provider", choices=["crossref", "wikipedia"], action="append", default=[]
    )
    p.add_argument(
        "--fetch-results",
        action="store_true",
        help="Retrieve public pages discovered by the selected providers",
    )
    p.add_argument(
        "--mock",
        action="store_true",
        help="Use a synthetic Orchid release and study corpus",
    )
    p.add_argument(
        "--model",
        action="store_true",
        help="Use the explicitly configured model endpoint",
    )
    p.add_argument(
        "--allow-remote-model",
        action="store_true",
        help="Permit remote model requests, which may incur charges",
    )
    p.add_argument(
        "--format",
        choices=["markdown", "text", "json", "wire", "csv"],
        default="markdown",
    )
    p.add_argument(
        "--json",
        dest="format",
        action="store_const",
        const="wire",
        help="Emit the protocol envelope",
    )
    p.add_argument("--sources", action="store_true")
    p.add_argument("--diagnostics", action="store_true")
    p.add_argument("--health", action="store_true")
    p.add_argument(
        "--providers", action="store_true", help="Actively probe the selected providers"
    )
    p.add_argument("--list-tools", action="store_true")
    p.add_argument("--evaluate", action="store_true")
    p.add_argument("--deadline", type=float, default=60)
    p.add_argument("--max-tool-calls", type=int, default=64)
    p.add_argument("--max-model-calls", type=int, default=2)
    p.add_argument("--since")
    p.add_argument("--until")
    p.add_argument("--language", default="")
    p.add_argument("--domain", action="append", default=[])
    p.add_argument("--criterion", action="append", default=[])
    return p


def json_print(value):
    print(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False))


async def run(args):
    if args.list_tools:
        json_print([v.describe() for v in REGISTRY.values()])
        return 0
    if args.evaluate:
        from .evaluation import evaluate

        result = await evaluate()
        json_print(result)
        return int(result["passed"] != len(result["cases"]))
    if args.health:
        json_print(
            {
                "agent_id": "oracle",
                "agent_version": __version__,
                "protocol_version": "1.0",
                "python": sys.version.split()[0],
                "manifest": json.loads(
                    resources.files("oracle")
                    .joinpath("agent.json")
                    .read_text(encoding="utf8")
                )["agent_id"],
                "core": "AVAILABLE",
                "pdf_parser": "AVAILABLE" if util.find_spec("pypdf") else "UNAVAILABLE",
                "fixture": "MOCK_ONLY",
                "live_probes_performed": False,
            }
        )
        return 0
    if args.mock and (
        args.provider or args.url or args.fetch_results or args.allow_remote_model
    ):
        raise ValueError(
            "Mock execution accepts only local fixtures and approved files."
        )
    if args.mode == "documents" and (
        args.provider or args.url or args.model or args.fetch_results
    ):
        raise ValueError("Document-only mode uses the approved workspace.")
    if not 0 <= args.max_tool_calls <= 256:
        raise ValueError("Tool budget must be between 0 and 256.")
    providers = [MockProvider()] if args.mock else []
    for name in dict.fromkeys(args.provider):
        providers.append(
            Crossref()
            if name == "crossref"
            else Wikipedia(os.getenv("ORACLE_WIKIMEDIA_CONTACT", ""))
        )
    if args.providers:
        statuses = {p.name: await p.health() for p in providers}
        if args.model and args.mock:
            statuses["model"] = "MOCK_ONLY"
        elif args.model:
            try:
                gateway = OpenAICompatibleGateway(
                    allow_remote=args.allow_remote_model, timeout=4
                )
                diag = await gateway.diagnostics()
                statuses["model"] = (
                    "AVAILABLE" if diag["model_available"] else "UNAVAILABLE"
                )
            except Exception as exc:
                statuses["model"] = (
                    "RATE_LIMITED"
                    if type(exc).__name__ == "RateLimited"
                    else failure_status(exc)
                )
        json_print({"providers": statuses, "selected": len(statuses)})
        return (
            0 if all(s in {"MOCK_ONLY", "AVAILABLE"} for s in statuses.values()) else 1
        )
    if not args.query and not args.interactive:
        raise ValueError(
            "Supply --query or --interactive. Use --help to see diagnostics."
        )
    allowed = set(REGISTRY)
    if not args.fetch_results and not args.url:
        allowed.discard("webpage_retriever")
    perms = set()
    files = {}
    if args.workspace:
        files = snapshots(args.workspace)
        perms.add("file_read")
    if providers:
        perms.add("research_read")
    if args.url or args.fetch_results:
        perms.add("web_read")
    model = None
    if args.model:
        perms.add("model_use")
        if args.mock:
            model = MockGateway()
        else:
            if not os.getenv("ORACLE_OPENAI_BASE_URL") or not os.getenv(
                "ORACLE_OPENAI_MODEL"
            ):
                raise ValueError(
                    "Configure ORACLE_OPENAI_BASE_URL and ORACLE_OPENAI_MODEL for standalone model use."
                )
            model = OpenAICompatibleGateway(allow_remote=args.allow_remote_model)
    host = ExecutionContext(
        frozenset(allowed),
        frozenset(perms),
        files=files,
        approved_urls=tuple(args.url),
        allow_discovered_urls=args.fetch_results,
        providers=tuple(providers),
        max_tool_calls=args.max_tool_calls,
        allow_query_export=bool(args.provider or args.model),
    )

    async def single(query):
        opts = {
            "use_model": args.model,
            "since": args.since,
            "until": args.until,
            "language": args.language,
            "domains": args.domain,
            "criteria": args.criterion,
        }
        if args.mode:
            opts["mode"] = args.mode
        req = {
            "protocol_version": "1.0",
            "task_id": uuid.uuid4().hex,
            "agent_id": "oracle",
            "query": query,
            "objective": query,
            "context": opts,
            "deadline_seconds": args.deadline,
            "max_model_calls": args.max_model_calls,
            "allowed_tools": sorted(allowed),
        }
        result = await research(req, host, model)
        if args.sources or args.diagnostics:
            json_print(
                {
                    **({"sources": result.catalog} if args.sources else {}),
                    **(
                        {
                            "diagnostics": result.diagnostics,
                            "usage": result.result.usage,
                            "limitations": result.result.limitations,
                        }
                        if args.diagnostics
                        else {}
                    ),
                }
            )
        else:
            print(result.render(args.format))
        return int(result.result.status not in {"completed", "partial"})

    code = await single(args.query) if args.query else 0
    if args.interactive:
        while True:
            try:
                query = input("Research question (empty to quit)> ").strip()
            except EOFError:
                break
            if not query:
                break
            code = await single(query)
    return code


def main():
    args = parser().parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        return asyncio.run(run(args))
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
