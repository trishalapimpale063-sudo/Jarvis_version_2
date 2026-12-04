"""Public JARVIS entry point and authority enforcement."""

import asyncio
from dataclasses import replace

from .advice import choose_tool, consult
from .contracts import REGISTRY, authorize, route
from .isolation import snapshot
from .knowledge import delegate
from .reporting import summarize
from .schemas import (
    AgentResult,
    ExecutionContext,
    Status,
    TaskError,
    TaskRequest,
    valid_id,
)
from .workflow import Session, regressed, revision
from .workspace import Budget, Workspace


def health():
    from . import __version__

    return {
        "agent_id": "forge",
        "version": __version__,
        "protocol_version": "1.0",
        "ready": True,
        "tools": len(REGISTRY),
        "model_required": False,
        "default_mode": "analyze",
    }


def steps_for(req, host):
    ctx = req.context
    allowed = {
        "steps",
        "use_model",
        "model_path",
        "cases",
        "log",
        "edit",
        "checkpoint",
        "memory_ids",
        "task_type",
    }
    if set(ctx) - allowed:
        raise TaskError(
            "context_fields",
            "Unknown engineering context field. Workspace and approvals belong to the host.",
            Status.BLOCKED,
        )
    if "use_model" in ctx and type(ctx["use_model"]) is not bool:
        raise TaskError("context_fields", "use_model must be a boolean.")
    if host.mode == "implement" and (
        ctx.get("use_model") or ctx.get("memory_ids") or "model_path" in ctx
    ):
        raise TaskError(
            "change_scope",
            "Use a separate analysis task for model and memory operations.",
            Status.BLOCKED,
        )
    if "steps" in ctx:
        steps = ctx["steps"]
    else:
        name = {
            "implement": "rollback" if "checkpoint" in ctx else "apply_patch",
            "verify": "verify",
            "propose": "propose",
        }.get(host.mode, ctx.get("task_type") or route(req.query + " " + req.objective))
        if not isinstance(name, str) or name not in REGISTRY:
            raise TaskError("tool_unknown", "Unknown engineering task category.")
        steps = [{"tool": name, "inputs": {k: ctx[k] for k in REGISTRY[name].fields if k in ctx}}]
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise TaskError("steps", "Supply one to eight authorized steps.")
    checked = []
    for step in steps:
        if (
            not isinstance(step, dict)
            or set(step) - {"tool", "inputs"}
            or not isinstance(step.get("tool"), str)
            or step["tool"] not in REGISTRY
        ):
            raise TaskError("tool_unknown", "Unknown tool or malformed step.", Status.BLOCKED)
        spec = REGISTRY[step["tool"]]
        inputs = step.get("inputs", {})
        authorize(spec, req, host)
        spec.validate(inputs)
        checked.append((spec, inputs))
    if any(s.effect == "write" for s, _ in checked) and len(checked) != 1:
        raise TaskError("change_scope", "Review and authorize one mutation per task.", Status.BLOCKED)
    return checked


async def perform(req, host, gateway, result, budget):
    steps = steps_for(req, host)
    route_warning = None
    if (
        steps[0][0].name == "repository_scan"
        and host.mode == "analyze"
        and "steps" not in req.context
        and "task_type" not in req.context
        and req.context.get("use_model")
        and gateway
        and "model_use" in host.permissions
        and not {"offline", "no_model"}.intersection(req.constraints)
        and req.max_model_calls >= 2
        and req.max_output_tokens >= 128
    ):
        from .contracts import INTENTS

        choices = {}
        for name in INTENTS:
            tool = REGISTRY[name]
            try:
                authorize(tool, req, host)
            except TaskError:
                continue
            choices[name] = tool.description
        try:
            name = await choose_tool(req, host, gateway, result.usage, choices)
            steps = [(REGISTRY[name], {})]
            # Reserve the entire classification allowance when token counts were unavailable.
            reserve = result.usage["output_tokens"] if result.usage["usage_reported_calls"] else 64
            req = replace(req, max_output_tokens=max(0, req.max_output_tokens - reserve))
        except TaskError as e:
            route_warning = str(e)
            req = replace(req, context={**req.context, "use_model": False})
    ws = (
        Workspace(host.workspace, budget)
        if any(s.name != "knowledge" for s, _ in steps) or req.context.get("model_path")
        else None
    )
    session = Session(ws, req, host)
    result.status = Status.PARTIAL if route_warning else Status.COMPLETED
    if route_warning:
        result.limitations.append(route_warning + " Local repository inspection was used.")

    async def run(name, inputs):
        budget.check()
        if getattr(host, "admit_tool", None):
            host.admit_tool(name)
        result.usage["tools"].append(name)
        # Disk reads and AST inspection are cooperative. A write transaction completes
        # its critical section before cancellation is acknowledged.
        worker = asyncio.create_task(asyncio.to_thread(session.run, name, inputs))
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            budget.stop.set()
            try:
                data = await worker
                if name in {"apply_patch", "rollback"}:
                    result.findings.append(
                        {
                            "tool": name,
                            "data": data,
                            "text": "Transaction completed before cancellation.",
                        }
                    )
            except Exception:
                pass
            raise

    for spec, inputs in steps:
        before = None
        if (
            spec.name == "apply_patch"
            and "verify" in req.allowed_tools
            and "verify" in host.allowed_tools
        ):
            authorize(REGISTRY["verify"], req, host)
            before = await run("verify", {"cases": req.context.get("cases", [])})
        if spec.name == "isolated_tests":
            if host.isolated_runner is None or not host.reviewed_snapshot:
                raise TaskError(
                    "runner_unavailable",
                    "Supply a reviewed snapshot and an isolated runner.",
                    Status.BLOCKED,
                )
            token, files = await asyncio.to_thread(lambda: snapshot(ws, session.indexed()))
            if token != host.reviewed_snapshot:
                raise TaskError(
                    "snapshot_changed",
                    "The test snapshot differs from the reviewed digest.",
                    Status.BLOCKED,
                )
            if getattr(host, "admit_tool", None):
                host.admit_tool(spec.name)
            result.usage["tools"].append(spec.name)
            data = await host.isolated_runner(files)
            if not isinstance(data, dict) or data.get("status") not in {
                "passed",
                "failed",
                "skipped",
                "blocked",
            }:
                raise TaskError("runner_result", "Invalid isolated runner result.", Status.PARTIAL)
            result.verification.append({"check": "isolated tests", **data})
            if data["status"] != "passed":
                result.status = Status.PARTIAL
        else:
            data = await run(spec.name, inputs)
        spec.validate_output(data)
        result.findings.append(
            {"tool": spec.name, "text": summarize(spec.name, data) or spec.description, "data": data}
        )
        if spec.name in {"debug", "verify", "propose"}:
            v = data.get("verification", data if spec.name == "verify" else {})
            if v:
                result.verification.append(
                    {
                        "check": v["runner"],
                        "passed": v["passed"],
                        "failed": v["failed"],
                        "blocked": v["blocked"],
                        "skipped_files": len(v["skipped_files"]),
                    }
                )
                if v["skipped_files"] or v["blocked"] or v["truncated"]:
                    result.limitations.append(
                        "Some regression checks were skipped, unsupported or truncated."
                    )
                if spec.name == "verify" and (
                    v["failed"] or v["blocked"] or v["skipped_files"] or not v["checks"]
                ):
                    result.status = Status.PARTIAL
                if spec.name == "debug" and not v["failed"]:
                    result.limitations.append(
                        "The reported failure was not reproduced by the supported checks."
                    )
                    result.status = Status.PARTIAL
        if spec.name == "propose":
            result.requires_confirmation = bool(data.get("patches"))
            if not result.requires_confirmation:
                result.limitations.append(
                    "A unique minimal edit could not be established from the available checks."
                )
                result.status = Status.PARTIAL
        if spec.name == "apply_patch":
            if before is None:
                result.limitations.append(
                    "Patch applied; behavioral verification requires a test grant."
                )
                result.status = Status.PARTIAL
            else:
                after = await run("verify", {"cases": req.context.get("cases", [])})
                regressions = regressed(before, after)
                result.verification.append(
                    {
                        "check": "before_after",
                        "before": before,
                        "after": after,
                        "regressions": regressions,
                    }
                )
                if regressions:
                    # Automatic reversal is scoped to this exact transaction; concurrent edits still win.
                    from .patching import rollback

                    restored = rollback(ws, data["checkpoint"], data["checkpoint"], host.state_dir)
                    result.verification.append({"check": "rollback", "status": "passed", **restored})
                    raise TaskError(
                        "regression",
                        "Previously passing behavior regressed. The change was rolled back.",
                        Status.FAILED,
                    )
                if after["failed"] or after["blocked"] or after["skipped_files"] or not after["checks"]:
                    result.status = Status.PARTIAL
                    result.limitations.append(
                        "The checkpoint is available. Behavioral verification is incomplete."
                    )
    if ws:
        result.limitations.extend(dict.fromkeys(ws.limits))
        if ws.limits and result.status == Status.COMPLETED:
            result.status = Status.PARTIAL
    if req.context.get("memory_ids"):
        ids = req.context["memory_ids"]
        if (
            not isinstance(ids, list)
            or not all(isinstance(k, str) and k in host.approved_memory_ids for k in ids)
            or "memory_read" not in host.permissions
            or host.memory is None
            or session.index is None
        ):
            raise TaskError(
                "memory_denied",
                "Memory references require host-approved IDs and current repository evidence.",
                Status.BLOCKED,
            )
        import hashlib

        scope = hashlib.sha256(str(ws.root).encode()).hexdigest()
        rows = host.memory.review(scope, revision(session.index))
        result.findings.extend(
            {
                "tool": "memory",
                "text": r["summary"]
                if not r["stale"]
                else "Stored note differs from the current repository revision.",
                "id": r["id"],
                "stale": r["stale"],
            }
            for r in rows
            if r["id"] in ids
        )
    if req.context.get("use_model"):
        if (
            gateway is None
            or "model_use" not in host.permissions
            or {"offline", "no_model"}.intersection(req.constraints)
            or not req.max_model_calls
            or not req.max_output_tokens
        ):
            result.limitations.append(
                "Model advice was unavailable or outside the task budget. Deterministic results are included."
            )
            result.status = Status.PARTIAL
        else:
            snippet = None
            if path := req.context.get("model_path"):
                authorize(REGISTRY["source_reader"], req, host)
                snippet = await run("source_reader", {"path": path})
            evidence = [
                {"tool": f["tool"], "data": str(f.get("data", {}))[:900]}
                for f in result.findings
                if f["tool"] not in {"source_reader", "git_diff", "propose", "apply_patch", "rollback"}
            ]
            advice = await consult(req, host, gateway, result.usage, evidence, snippet)
            result.findings.append(
                {
                    "tool": "model",
                    "classification": "unverified recommendation",
                    "text": advice["advice"],
                }
            )
            if advice["edit"] and host.mode == "propose":
                authorize(REGISTRY["propose"], req, host)
                data = await run("propose", {"edit": advice["edit"]})
                result.findings.append(
                    {"tool": "propose", "text": "Model-proposed diff for review.", "data": data}
                )
                result.requires_confirmation = True
                if all(l.startswith("A unique minimal edit") for l in result.limitations):
                    result.limitations.clear()
                    result.status = Status.COMPLETED
    result.suggested_next_steps.extend(delegate(req.objective))
    result.summary = " ".join(item["text"] for item in result.findings if item.get("text"))[:1400]
    if result.status == Status.PARTIAL and result.limitations:
        result.summary += " " + result.limitations[0]
    for item in result.findings:
        for key in ("path", "file"):
            data = item.get("data", {})
            if isinstance(data, dict) and isinstance(data.get(key), str):
                result.sources.append({"id": data[key], "name": data[key], "kind": "workspace_file"})


async def execute_task(request, context, gateway=None):
    candidate = (
        request.get("task_id") if isinstance(request, dict) else getattr(request, "task_id", None)
    )
    result = AgentResult(candidate if valid_id(candidate) else "invalid")
    task = watch = None
    try:
        req = TaskRequest.parse(request)
        host = ExecutionContext.adopt(context)
        if host.mode not in {"analyze", "propose", "implement", "verify"}:
            raise TaskError("mode", "Unknown host execution mode.", Status.BLOCKED)
        budget = Budget(req.deadline_seconds, host.cancel)
        budget.check()
        task = asyncio.create_task(perform(req, host, gateway, result, budget))
        wait = {task}
        if host.cancel is not None:
            watch = asyncio.create_task(host.cancel.wait())
            wait.add(watch)
        done, _ = await asyncio.wait(
            wait, timeout=req.deadline_seconds, return_when=asyncio.FIRST_COMPLETED
        )
        if task in done:
            await task
        elif watch and watch in done:
            raise TaskError("cancelled", "Task cancelled by the host.", Status.CANCELLED)
        else:
            raise TaskError("timeout", "Task deadline reached.", Status.PARTIAL)
    except TaskError as e:
        result.status, result.summary = e.status, str(e)
        result.errors.append({"code": e.code, "message": str(e)})
    except asyncio.CancelledError:
        result.status, result.summary = Status.CANCELLED, "Task cancelled."
    except (ValueError, KeyError, TypeError, SyntaxError, RecursionError):
        result.status, result.summary = Status.FAILED, "Invalid or unsupported engineering input."
        result.errors.append({"code": "invalid_input", "message": result.summary})
    except (OSError, TimeoutError) as e:
        result.status, result.summary = (
            Status.BLOCKED,
            "The workspace or isolated runtime is unavailable.",
        )
        result.errors.append({"code": type(e).__name__, "message": result.summary})
    except Exception as e:
        result.status, result.summary = Status.FAILED, "Engineering operation failed."
        result.errors.append({"code": type(e).__name__, "message": result.summary})
    finally:
        pending = [t for t in (watch, task) if t and not t.done()]
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
    return result
