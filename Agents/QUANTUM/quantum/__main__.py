"""Command-line interface for standalone development. Read-only analysis by default.

    python -m quantum --query "Analyze this dataset" --dataset ./sample.csv
    python -m quantum --mode explore --dataset ./sample.csv
    python -m quantum --mode statistics --dataset ./sample.csv --target income --group region
    python -m quantum --mode train --dataset ./sample.csv --target outcome --allow-training
    python -m quantum --mode benchmark --suite ./suite.json --mock --allow-benchmark
    python -m quantum --mode evaluate-agent --input ./agent_results.json
    python -m quantum --mock --query "Test quantitative reasoning workflow"
    python -m quantum --health | --list-tools [--json] | --hardware | --diagnostics ollama|openai
    python -m quantum --request -        (one protocol-1.0 request on stdin, result JSON on stdout)
    python -m quantum --list-models | --approve-model NAME:VERSION | --reject-model NAME:VERSION | --list-runs
    python -m quantum --memory review|export | --memory-delete ID

Explicit authorisation flags: --allow-training (CPU-heavy model fitting), --allow-write (artifacts,
tracking and registry in --workspace), --allow-benchmark (sends prompts to models; real providers
also need --price MODEL=IN,OUT per million tokens and --spending-limit USD).
"""

import argparse
import asyncio
import json
import os
import sys
import uuid
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from pathlib import Path
from typing import Any

from . import __version__
from .schemas import ExecutionContext, ResourceBudget, strict_json

MODES = ("explore", "quality", "statistics", "train", "forecast", "anomaly", "cluster", "preprocess", "visualize", "benchmark", "evaluate-agent", "multi-agent", "routing",
         "failure-analysis", "experiment-design", "drift", "evaluate-model", "research", "resources")
DEFAULT_QUERIES = {"explore": "Explore and summarise this dataset", "quality": "Audit the quality of this dataset", "statistics": "Analyse the statistical relationships in this dataset",
                   "train": "Train and evaluate a predictive model", "forecast": "Forecast the series", "anomaly": "Find unusual values", "cluster": "Find groups in the data",
                   "visualize": "Visualise this dataset", "benchmark": "Benchmark the models on the suite", "evaluate-agent": "Evaluate the specialist results",
                   "multi-agent": "Compare the configurations", "failure-analysis": "Classify the failures", "drift": "Check for drift", "evaluate-model": "Check generalisation",
                   "resources": "Report hardware and budget", "routing": "Recommend model routing", "experiment-design": "Design the experiment", "preprocess": "Preprocess the dataset"}


def manifest() -> dict:
    return json.loads(files("quantum").joinpath("agent.json").read_text(encoding="utf8"))


def health() -> tuple[bool, dict]:
    report: dict[str, Any] = {"version": __version__, "python": sys.version.split()[0]}
    ok = True
    try:
        from . import knowledge
        from .registry import REGISTRY

        m = manifest()
        checks = {"agent_id": m["agent_id"] == "quantum", "protocol_version": m["protocol_version"] == "1.0", "version": m["agent_version"] == __version__,
                  "tools_match_registry": sorted(m["available_tools"]) == sorted(REGISTRY), "entry_point": m["entry_point"] == "quantum:execute_task"}
        root = Path(__file__).resolve().parents[1] / "agent.json"
        if root.is_file():
            checks["root_manifest_identical"] = json.loads(root.read_text(encoding="utf8")) == m
        report["checks"] = checks
        report["tools"] = len(REGISTRY)
        report["knowledge_notes"] = len(knowledge.notes())
        ok = all(checks.values())
    except Exception as exc:  # health must report, not crash
        report["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        ok = False
    deps = {}
    for dist in ("jsonschema", "numpy", "pandas", "scipy", "scikit-learn"):
        try:
            deps[dist] = version(dist)
        except PackageNotFoundError:
            deps[dist] = "missing"
            ok = False
    report["dependencies"] = deps
    report["optional"] = {}
    for dist in ("openpyxl", "defusedxml", "pyarrow", "psutil"):
        try:
            report["optional"][dist] = version(dist)
        except PackageNotFoundError:
            report["optional"][dist] = "not installed"
    return ok, report


def read_dataset(path: str, budget: ResourceBudget) -> tuple[str, bytes]:
    p = Path(path)
    if p.is_symlink():
        raise SystemExit(f"Refusing symlinked dataset path: {path}")
    p = p.resolve()
    if not p.is_file():
        raise SystemExit(f"Dataset not found: {path}")
    size = p.stat().st_size
    if size > budget.max_file_mb * 2**20:
        raise SystemExit(f"{path} is {size / 2**20:.1f} MB; the authorised maximum is {budget.max_file_mb} MB (use --max-file-mb to authorise more).")
    return p.name, p.read_bytes()


def gateway_for(args: argparse.Namespace) -> Any:
    from .gateway import MockGateway, OllamaGateway, OpenAICompatibleGateway

    if args.mock:
        return MockGateway()
    if args.provider == "ollama":
        return OllamaGateway(model=args.model)
    if args.provider == "openai":
        return OpenAICompatibleGateway(model=args.model, allow_remote=args.allow_remote)
    return None


def workspace(args: argparse.Namespace) -> Path:
    return Path(args.workspace or os.getenv("QUANTUM_WORKSPACE") or ".quantum").resolve()


def host_for(args: argparse.Namespace, gateway: Any, files_: dict[str, bytes]) -> ExecutionContext:
    from .registry import REGISTRY

    perms = set()
    if files_:
        perms.add("file_read")
    if gateway is not None:
        perms.add("model_use")
    if args.allow_training:
        perms.add("model_training")
    if args.allow_write:
        perms.add("artifact_write")
    if args.allow_benchmark:
        perms.add("benchmark_execute")
    if args.reasoning_model:
        perms.add("deep_reasoning")
    pricing: dict[str, dict] = {}
    for spec in args.price or []:
        name, _, nums = spec.partition("=")
        a, _, b = nums.partition(",")
        pricing[name] = {"input_per_mtok": float(a), "output_per_mtok": float(b or a)}
    if args.mock:
        pricing.setdefault("mock-model", {"input_per_mtok": 0.0, "output_per_mtok": 0.0, "local": True})
    budget = ResourceBudget(max_train_seconds=args.max_train_seconds, max_ram_mb=args.max_ram_mb, max_workers=args.workers, max_file_mb=args.max_file_mb, isolate_training=not args.in_process)
    return ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=frozenset(perms), files=files_, model=args.model, reasoning_model=args.reasoning_model,
                            model_timeout=args.model_timeout, budget=budget, workspace=workspace(args) if args.allow_write or args.workspace else None,
                            spending_limit_usd=args.spending_limit, pricing=pricing)


def build_request(args: argparse.Namespace, query: str, files_: dict[str, bytes]) -> dict:
    from .registry import REGISTRY

    context: dict[str, Any] = {}
    if args.input:
        data = strict_json(Path(args.input).read_text(encoding="utf8"))
        if isinstance(data, list):
            data = {"records": data}
        if not isinstance(data, dict):
            raise SystemExit("--input must contain a JSON object or a list of records.")
        context.update(data)
    if args.suite:
        context["suite"] = strict_json(Path(args.suite).read_text(encoding="utf8"))
        context["models"] = args.models or (["mock-model"] if args.mock else [])
    if args.context:
        extra = strict_json(args.context)
        if not isinstance(extra, dict):
            raise SystemExit("--context must be a JSON object.")
        context.update(extra)
    names = list(files_)
    if names:
        context["dataset"] = {"file": names[0], **({"synthetic": True} if args.synthetic else {})}
    if len(names) > 1:
        context["baseline_dataset"] = {"file": names[1]}
    for key in ("target", "group", "time_column", "value_column"):
        if getattr(args, key, None):
            context[key] = getattr(args, key)
    if args.horizon:
        context["horizon"] = args.horizon
    if args.mode:
        context["mode"] = args.mode.replace("-", "_")
    if args.report:
        context["report"] = True
    if args.export:
        context["export"] = True
    calls = args.max_model_calls
    if args.suite:
        calls = max(calls, min(100, len(context["suite"].get("items", [])) * max(1, len(context["models"]))))
    return {"protocol_version": "1.0", "task_id": f"cli-{uuid.uuid4().hex[:12]}", "agent_id": "quantum", "query": query, "objective": args.objective or query, "context": context,
            "constraints": [], "allowed_tools": sorted(REGISTRY), "deadline_seconds": args.deadline, "max_model_calls": calls, "max_output_tokens": args.max_output_tokens}


def render(result: dict) -> str:
    lines = [f"QUANTUM — status: {result['status']}", f"Summary: {result['summary']}", ""]
    if result["findings"]:
        lines.append("Findings:")
        lines += [f"  {i}. {f['text']}" for i, f in enumerate(result["findings"], 1)]
    calcs = [c for c in result["calculations"] if not c["name"].startswith("visualization:") and len(c["value"]) < 60]
    if calcs:
        lines.append("Calculations:")
        lines += [f"  {c['name']} = {c['value']} {c['unit']} ({c['basis']})" for c in calcs[:40]]
        if len(calcs) > 40:
            lines.append(f"  ... {len(calcs) - 40} more (use --json)")
    charts = [c for c in result["calculations"] if c["name"].startswith("visualization:")]
    if charts:
        lines.append(f"Visualizations: {len(charts)} spec(s) (use --json to see them)")
    for head, key in (("Risks", "risks"), ("Limitations", "limitations")):
        if result[key]:
            lines.append(f"{head}:")
            lines += [f"  - {x}" for x in result[key]]
    if result["suggested_next_steps"]:
        lines.append("Next steps:")
        lines += [f"  - [{s['type']}{' -> ' + s['agent_id'].upper() if s.get('agent_id') else ''}] {s['objective']}" for s in result["suggested_next_steps"]]
    if result["errors"]:
        lines.append("Errors: " + "; ".join(f"{e['code']}: {e['message']}" for e in result["errors"]))
    u = result["usage"]
    lines.append(f"Usage: model calls {u['model_calls']}, tokens in/out {u['input_tokens']}/{u['output_tokens']}, tools {len(u['tools'])}, {u.get('elapsed_ms', 0)} ms"
                 + (f", compute {u['compute']['seconds']} s peak {u['compute']['peak_rss_mb']} MB" if u.get("compute") else ""))
    return "\n".join(lines)


def admin(args: argparse.Namespace) -> int | None:
    """Host/user actions that never run inside execute_task."""
    if args.list_models or args.approve_model or args.reject_model:
        from .mlops.registry import ModelRegistry

        reg = ModelRegistry(workspace(args))
        if args.approve_model or args.reject_model:
            name, _, ver = (args.approve_model or args.reject_model).partition(":")
            out = reg.decide(name, int(ver), "approved" if args.approve_model else "rejected", by=os.getenv("USERNAME") or os.getenv("USER") or "cli-user")
            print(json.dumps(out, indent=2))
        else:
            print(json.dumps([{k: m[k] for k in ("name", "version", "status", "family", "dataset_version", "artifact_id", "rollback_to", "created", "decided")} for m in reg.list_models()], indent=2))
        return 0
    if args.list_runs:
        from .experiments.tracking import Tracker

        print(json.dumps([{k: r[k] for k in ("id", "experiment", "kind", "status", "dataset_version", "seed", "created")} for r in Tracker(workspace(args)).list_runs()], indent=2))
        return 0
    if args.memory or args.memory_delete:
        from .memory import ScopedMemory

        mem = ScopedMemory(workspace(args) / "memory.sqlite3", args.memory_scope)
        if args.memory_delete:
            print(json.dumps({"deleted_versions": mem.delete(args.memory_delete)}))
        elif args.memory == "export":
            print(json.dumps(mem.export(), indent=2, ensure_ascii=False))
        else:
            print(json.dumps(mem.review(), indent=2))
        return 0
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="quantum", description="QUANTUM data-science, machine-learning and evaluation specialist (read-only by default).")
    ap.add_argument("--query", "-q")
    ap.add_argument("--objective")
    ap.add_argument("--mode", choices=MODES)
    ap.add_argument("--dataset", action="append", help="Dataset file (CSV/TSV/JSON/JSONL/XLSX/Parquet/SQLite). A second --dataset is the drift baseline.")
    ap.add_argument("--synthetic", action="store_true", help="Declare the dataset synthetic (results labelled accordingly)")
    ap.add_argument("--target")
    ap.add_argument("--group")
    ap.add_argument("--time-column")
    ap.add_argument("--value-column")
    ap.add_argument("--horizon", type=int)
    ap.add_argument("--suite", help="Benchmark suite JSON")
    ap.add_argument("--models", nargs="+", help="Model identifiers to benchmark")
    ap.add_argument("--input", help="JSON file merged into request.context (a list becomes context.records)")
    ap.add_argument("--context", help="Inline JSON object merged into request.context")
    ap.add_argument("--report", action="store_true", help="Append a Markdown report")
    ap.add_argument("--export", action="store_true", help="Export charts/report/data as artifacts (needs --allow-write)")
    ap.add_argument("--json", action="store_true", help="Print the protocol 1.0 result JSON")
    ap.add_argument("--mock", action="store_true", help="Use the deterministic mock gateway (no credentials)")
    ap.add_argument("--provider", choices=["ollama", "openai"])
    ap.add_argument("--model")
    ap.add_argument("--reasoning-model")
    ap.add_argument("--allow-remote", action="store_true", help="Permit a remote (possibly paid) OpenAI-compatible endpoint")
    ap.add_argument("--allow-training", action="store_true", help="Authorise model training (CPU-heavy)")
    ap.add_argument("--allow-write", action="store_true", help="Authorise writing artifacts, runs and registry entries to --workspace")
    ap.add_argument("--allow-benchmark", action="store_true", help="Authorise sending benchmark prompts to models")
    ap.add_argument("--price", action="append", help="MODEL=INPUT,OUTPUT USD per million tokens (0 for local models)")
    ap.add_argument("--spending-limit", type=float, default=0.0, help="USD ceiling for paid benchmark calls (default 0)")
    ap.add_argument("--workspace", help="Directory for artifacts, tracking, registry and memory (default .quantum)")
    ap.add_argument("--max-train-seconds", type=float, default=120)
    ap.add_argument("--max-ram-mb", type=int, default=1536)
    ap.add_argument("--max-file-mb", type=int, default=200)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--in-process", action="store_true", help="Train in a thread instead of a watched child process (no RAM isolation)")
    ap.add_argument("--deadline", type=float, default=300)
    ap.add_argument("--max-model-calls", type=int, default=3)
    ap.add_argument("--max-output-tokens", type=int, default=3000)
    ap.add_argument("--model-timeout", type=float, default=60)
    ap.add_argument("--request", help="Read one protocol-1.0 request JSON from a file or '-' for stdin")
    ap.add_argument("--health", action="store_true")
    ap.add_argument("--list-tools", action="store_true")
    ap.add_argument("--hardware", action="store_true")
    ap.add_argument("--diagnostics", choices=["ollama", "openai", "mock"])
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--approve-model", metavar="NAME:VERSION")
    ap.add_argument("--reject-model", metavar="NAME:VERSION")
    ap.add_argument("--list-runs", action="store_true")
    ap.add_argument("--memory", choices=["review", "export"])
    ap.add_argument("--memory-delete", metavar="ID")
    ap.add_argument("--memory-scope", default="default")
    ap.add_argument("--eval", action="store_true", help="Run the evaluation suite (source checkout only)")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if args.health:
        ok, report = health()
        print(json.dumps({"healthy": ok, **report}, indent=2))
        return 0 if ok else 1
    if args.list_tools:
        from .registry import REGISTRY

        print(json.dumps([REGISTRY[k].describe() for k in sorted(REGISTRY)] if args.json else sorted(REGISTRY), indent=2, default=str))
        return 0
    if args.hardware:
        from .runtime import budgets, hardware

        print(json.dumps({"hardware": hardware.inspect(workspace(args)), "default_budget": budgets.describe(ResourceBudget())}, indent=2))
        return 0
    if args.diagnostics:
        try:
            from .gateway import MockGateway, OllamaGateway, OpenAICompatibleGateway

            gw = MockGateway() if args.diagnostics == "mock" else OllamaGateway(model=args.model) if args.diagnostics == "ollama" else OpenAICompatibleGateway(model=args.model, allow_remote=args.allow_remote)
            print(json.dumps(asyncio.run(gw.diagnostics()), indent=2))
            return 0
        except Exception as exc:  # diagnostics must report, not crash
            print(json.dumps({"provider": args.diagnostics, "reachable": False, "error": f"{type(exc).__name__}: {exc}"[:300]}, indent=2))
            return 2
    handled = admin(args)
    if handled is not None:
        return handled
    if args.eval:
        root = Path(__file__).resolve().parents[1]
        if not (root / "evaluations" / "run.py").is_file():
            print("The evaluation suite ships with the source checkout (evaluations/run.py).")
            return 2
        sys.path.insert(0, str(root))
        from evaluations.run import main as run_eval

        return run_eval([])
    from .agent import execute_task

    budget = ResourceBudget(max_file_mb=args.max_file_mb)
    files_ = dict(read_dataset(p, budget) for p in (args.dataset or [])[:2])
    gateway = gateway_for(args)
    if args.request:
        raw = sys.stdin.read() if args.request == "-" else Path(args.request).read_text(encoding="utf8")
        result = asyncio.run(execute_task(strict_json(raw), host_for(args, gateway, files_), gateway))
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
        return 0
    query = args.query or DEFAULT_QUERIES.get(args.mode or "", None)
    if not query and (files_ or args.input or args.suite):
        query = "Analyse the supplied data"
    if not query:
        ap.error("--query is required unless --mode, --dataset, --input or --suite supplies the task (or use --health, --list-tools, --hardware, --diagnostics, --request)")
    out = asyncio.run(execute_task(build_request(args, query, files_), host_for(args, gateway, files_), gateway)).to_dict()
    print(json.dumps(out, indent=2, ensure_ascii=False) if args.json else render(out))
    return 0 if out["status"] in {"completed", "partial", "needs_clarification", "blocked"} else 1


if __name__ == "__main__":
    sys.exit(main())
