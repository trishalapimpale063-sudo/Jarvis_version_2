"""Standalone, one-shot assessment interface."""

import argparse
import asyncio
import json
import os
import sys
import tempfile
import uuid
from importlib.resources import files
from pathlib import Path

from . import __version__, execute_task
from .consult import MockGateway
from .dependencies import OSVProvider
from .findings import TOKEN, locator
from .gateway import OpenAICompatibleGateway
from .policy import Action, Authority, DeviceSession, Grant
from .registry import MODES, REGISTRY
from .reporting import assessment, format_report
from .schemas import AgentResult, ExecutionContext, Status, TaskError, strict_json
from .scope import Budget, Limits, Workspace, local_path, relative


def parser():
    p = argparse.ArgumentParser(
        prog="sentinel", description="Read-only local defensive security assessment"
    )
    p.add_argument("--query", default="Review the approved evidence")
    p.add_argument("--mode", choices=sorted({*MODES, "policy"}))
    p.add_argument("--workspace", type=Path)
    p.add_argument(
        "--input", action="append", type=Path, help="Approved file. Relative to --workspace if supplied."
    )
    p.add_argument("--format", choices=["json", "markdown", "text"], default="json")
    p.add_argument("--output", type=Path, help="Create a new report. Existing files are preserved.")
    p.add_argument(
        "--finding-export", type=Path, help="Create a new JSON file of evidence-linked findings."
    )
    p.add_argument("--baseline", type=Path, help="Trusted JSON map of relative names to SHA-256 values.")
    p.add_argument("--tool-policy", type=Path, help="Trusted JSON map of agent IDs to allowed tools.")
    p.add_argument("--authority", type=Path, help="Trusted host grant fixture for a local policy decision.")
    p.add_argument(
        "--osv",
        action="append",
        metavar="ECOSYSTEM:NAME:VERSION",
        help="Authorize one exact public package lookup.",
    )
    p.add_argument(
        "--mock",
        action="store_true",
        help="Use deterministic model and explicitly labeled fixture evidence when none supplied.",
    )
    p.add_argument("--model", metavar="MODEL", help="Enable the configured OpenAI-compatible provider.")
    p.add_argument("--allow-remote-model", action="store_true")
    p.add_argument("--deadline", type=float, default=60)
    p.add_argument("--max-files", type=int, default=120)
    p.add_argument("--health", action="store_true")
    p.add_argument("--list-tools", action="store_true")
    p.add_argument("--diagnostics", action="store_true")
    p.add_argument("--evaluate", action="store_true")
    p.add_argument(
        "--references",
        action="store_true",
        help="Show the offline reference index with provenance and limitations.",
    )
    p.add_argument(
        "--file-ref", type=str, help="Compute the report reference for a known project-relative path."
    )
    p.add_argument(
        "--locate", help="Resolve a report reference within an explicitly selected local workspace."
    )
    return p


def approved_json(path):
    full = local_path(path)
    data = Workspace(full.parent).read(full.name, 256000)
    if len(data) > 256000:
        raise ValueError("Input too large.")
    return strict_json(data.decode("utf-8-sig"))


def create_export(path, text):
    if path is None:
        return
    parent = local_path(path.parent)
    name = relative(path.name)
    out = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=parent, delete=False)
    staged = Path(out.name)
    try:
        with out:
            out.write(text + "\n")
        # An atomic no-clobber link exposes the finished report only after the write succeeds.
        os.link(staged, parent / name)
    finally:
        staged.unlink(missing_ok=True)


def build_context(args):
    root = Workspace(args.workspace) if args.workspace else None
    selected = None
    if args.input:
        if root is None:
            root = Workspace(local_path(args.input[0]).parent)
        selected = []
        for path in args.input:
            full = (root.root / path if args.workspace else path).absolute()
            try:
                name = relative(full.relative_to(root.root).as_posix())
                local_path(root.root / name)
                selected.append(name)
            except ValueError:
                raise TaskError(
                    "scope_denied", "Selected file is outside the workspace.", Status.BLOCKED
                ) from None
    if args.mock and root is None:
        root = Workspace(Path(str(files("sentinel").joinpath("samples", "exposure"))))
    policy = approved_json(args.tool_policy) if args.tool_policy else {}
    if not isinstance(policy, dict) or not all(
        isinstance(v, list) and all(isinstance(s, str) for s in v) for v in policy.values()
    ):
        raise ValueError("Invalid tool policy.")
    baseline = approved_json(args.baseline) if args.baseline else {}
    if not isinstance(baseline, dict):
        raise ValueError("Invalid baseline.")
    perms = {"file_read"}
    tools = set(MODES)
    opts = {}
    gateway = None
    if selected:
        opts["files"] = selected
    if args.mode:
        opts["mode"] = args.mode
    if args.model or args.mock:
        gateway = (
            MockGateway()
            if args.mock
            else OpenAICompatibleGateway(model=args.model, allow_remote=args.allow_remote_model, timeout=5)
        )
        opts["use_model"] = True
        tools.add("model_consult")
        perms.add("model_use")
    provider = None
    if args.osv:
        coords = [x.split(":") for x in args.osv]
        if len(coords) > 10 or any(len(c) != 3 or c[0] not in {"npm", "PyPI"} for c in coords):
            raise ValueError("Use up to ten exact OSV coordinates.")
        provider = OSVProvider(tuple(tuple(c) for c in coords))
        opts["live_advisories"] = True
        perms.add("advisory_lookup")
        tools.add("advisory_lookup")
    ctx = ExecutionContext(
        allowed_tools=frozenset(tools),
        permissions=frozenset(perms),
        workspace=root,
        limits=Limits(files=args.max_files),
        specialist_tools={a: frozenset(t) for a, t in policy.items()},
        baseline=baseline,
        advisory_provider=provider,
        model=args.model,
    )
    req = dict(
        protocol_version="1.0",
        task_id=uuid.uuid4().hex,
        agent_id="sentinel",
        query=args.query,
        objective=args.query,
        allowed_tools=sorted(tools),
        context=opts,
        deadline_seconds=args.deadline,
        max_model_calls=2,
        max_output_tokens=192,
    )
    return req, ctx, gateway


def policy_probe(args):
    if not args.authority or len(args.input or []) != 1:
        raise ValueError("Policy review needs a proposed action and trusted authority.")
    proposed = approved_json(args.input[0])
    raw = approved_json(args.authority)
    grants = tuple(
        Grant(Action(**g["action"]), g["permission"], g.get("requires_confirmation", False))
        for g in raw["grants"]
    )
    authority = Authority(
        raw["agent"],
        raw["task"],
        frozenset(raw["tools"]),
        frozenset(raw["permissions"]),
        grants,
        frozenset(Action(**c) for c in raw.get("confirmations", [])),
        raw.get("remote", False),
        DeviceSession(**raw["device"]) if "device" in raw else None,
    )
    req = dict(
        protocol_version="1.0",
        task_id=authority.task,
        agent_id="sentinel",
        query=args.query,
        objective=args.query,
        allowed_tools=["policy"],
        context={"mode": "policy", "action": proposed},
        deadline_seconds=args.deadline,
    )
    ctx = ExecutionContext(
        allowed_tools=frozenset({"policy"}), permissions=frozenset({"policy_review"}), authority=authority
    )
    return req, ctx, None


async def run(args):
    if args.health:
        return {
            "agent_id": "sentinel",
            "version": __version__,
            "protocol_version": "1.0",
            "status": "ready",
            "tools": len(REGISTRY),
        }, 0
    if args.list_tools:
        return [t.describe() for t in REGISTRY.values()], 0
    if args.references:
        return strict_json(files("sentinel").joinpath("references.json").read_text("utf-8")), 0
    if args.file_ref:
        return {"reference": locator(relative(args.file_ref))}, 0
    if args.locate:
        if not args.workspace:
            raise ValueError("A local workspace is required.")
        workspace = Workspace(args.workspace)
        for name in workspace.names(Budget(Limits(), min(60, args.deadline))):
            if locator(name) == args.locate:
                return {"reference": args.locate, "relative_path": TOKEN.sub("[REDACTED]", name)}, 0
        return {"matched": False}, 1
    if args.evaluate:
        from .evaluation import evaluate

        report = await evaluate()
        return report, 0 if report["failed"] == 0 else 1
    if args.diagnostics:
        diagnostics = {
            "local": "ready",
            "mock": "available",
            "advisory_snapshot": "available",
            "live_osv": "opt_in",
            "model": "not_requested",
        }
        if args.model:
            gateway = OpenAICompatibleGateway(
                model=args.model, allow_remote=args.allow_remote_model, timeout=3
            )
            try:
                d = await asyncio.wait_for(gateway.diagnostics(), 4)
                diagnostics["model"] = "available" if d["model_available"] else "selected_model_unavailable"
            except Exception:
                diagnostics["model"] = "unavailable"
        return diagnostics, 0
    req, ctx, gateway = policy_probe(args) if args.mode == "policy" else build_context(args)
    result = await execute_task(req, ctx, gateway)
    if args.mock:
        result.assumptions.append("Model output used a deterministic fixture.")
        if not args.workspace and not args.input:
            result.assumptions.append("Evidence came from the packaged synthetic example.")
            if result.calculations:
                result.calculations[0]["basis"] = "hypothetical"
            result.summary = "Synthetic fixture. " + result.summary
    report = format_report(result, args.format)
    create_export(args.output, report)
    if args.finding_export:
        issues = assessment(result).get("issues", [])
        create_export(args.finding_export, json.dumps(issues, indent=2))
    return report, 0 if result.status == "completed" and not any(
        c["status"] == "failed" for c in result.verification
    ) else 1


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        output, code = asyncio.run(run(args))
    except (TaskError, OSError, ValueError, KeyError, TypeError, RuntimeError, RecursionError) as err:
        result = AgentResult("cli")
        result.status = err.status if isinstance(err, TaskError) else Status.FAILED
        result.summary = "Check the selected local scope, input format, budgets, provider settings and export destination."
        result.errors.append(
            {"code": err.code if isinstance(err, TaskError) else "cli_input", "message": result.summary}
        )
        output, code = format_report(result, args.format), 2
    print(output if isinstance(output, str) else json.dumps(output, indent=2, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
