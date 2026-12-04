"""Watched execution of compute-heavy jobs in a child process that can be terminated.

Only allow-listed, QUANTUM-defined job functions can run here; this is not a general code
execution facility and no model or task data can name a different target. The parent
polls the child every 50 ms and terminates the whole process tree when the time limit,
the RAM limit, the task deadline or a cancellation is reached.

RAM enforcement is a polled soft limit (psutil resident set size of the child tree): a
very fast allocation can overshoot briefly before termination. Without psutil only time,
deadline and cancellation are enforced, and the result says so.
"""

import asyncio
import importlib
import os
import pickle
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from ..schemas import ResourceBudget, Status, TaskError

ALLOWED_TARGETS = frozenset({
    "quantum.ml.worker:supervised_job",
    "quantum.ml.worker:clustering_job",
    "quantum.ml.worker:anomaly_job",
    "quantum.runtime.sandbox:probe_job",
})


def probe_job(payload: dict) -> dict:
    """Deterministic test workload: sleep, allocate memory in steps, or fail."""
    kind = payload.get("kind")
    if kind == "sleep":
        time.sleep(float(payload.get("seconds", 1)))
        return {"slept": payload.get("seconds", 1)}
    if kind == "allocate":
        import numpy as np

        blocks = []
        for _ in range(int(payload.get("steps", 10))):
            blocks.append(np.ones(int(payload.get("step_mb", 50)) * 2**20 // 8))
            time.sleep(0.1)
        return {"allocated_mb": sum(b.nbytes for b in blocks) / 2**20}
    if kind == "fail":
        raise ValueError("probe failure")
    return {"ok": True}


def _tree_rss(pid: int) -> int | None:
    try:
        import psutil
    except ImportError:
        return None
    try:
        p = psutil.Process(pid)
        procs = [p, *p.children(recursive=True)]
        total = 0
        for q in procs:
            try:
                total += q.memory_info().rss
            except psutil.Error:
                pass
        return total
    except psutil.Error:
        return 0


def _kill_tree(proc: Any) -> None:
    try:
        import psutil

        for child in psutil.Process(proc.pid).children(recursive=True):
            try:
                child.kill()
            except psutil.Error:
                pass
    except Exception:  # psutil missing or process already gone
        pass
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def _child_env() -> dict:
    env = dict(os.environ)
    root = str(Path(__file__).resolve().parents[2])  # directory containing the quantum package
    env["PYTHONPATH"] = root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONDONTWRITEBYTECODE"] = env.get("PYTHONDONTWRITEBYTECODE", "")
    return env


async def run_isolated(target: str, payload: Any, budget: ResourceBudget, cancel: asyncio.Event | None = None, seconds: float | None = None, poll: float = 0.05) -> dict:
    """Run an allow-listed job in ``python -m quantum.runtime.child``; return {"result", "resources"}.

    The child is a fresh interpreter, so the host's ``__main__`` is never re-imported (unlike
    multiprocessing's spawn method). Parent and child exchange pickles over private pipes;
    both ends are QUANTUM code, and nothing read from disk or the network is unpickled.
    """
    if target not in ALLOWED_TARGETS:
        raise TaskError("forbidden_target", "Only QUANTUM's allow-listed job functions can run in the sandbox.", Status.BLOCKED)
    limit_s = float(seconds if seconds is not None else budget.max_train_seconds)
    limit_bytes = budget.max_ram_mb * 2**20
    blob = pickle.dumps((target, payload, budget.max_workers), protocol=pickle.HIGHEST_PROTOCOL)
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    start = time.monotonic()
    proc = subprocess.Popen([sys.executable, "-m", "quantum.runtime.child"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=_child_env(), creationflags=flags)
    out: dict[str, bytes] = {}

    def pump() -> None:
        try:
            proc.stdin.write(blob)
            proc.stdin.close()
        except OSError:
            pass
        out["stdout"] = proc.stdout.read()

    def drain() -> None:
        out["stderr"] = proc.stderr.read()[-4000:]

    workers = [threading.Thread(target=pump, daemon=True), threading.Thread(target=drain, daemon=True)]
    for w in workers:
        w.start()
    peak = 0
    rss_method = "psutil"
    stopped: str | None = None
    try:
        while proc.poll() is None or workers[0].is_alive():
            if cancel is not None and cancel.is_set():
                stopped = "cancelled"
                raise asyncio.CancelledError
            elapsed = time.monotonic() - start
            if elapsed > limit_s:
                stopped = "time"
                raise TaskError("resource_limit", f"Job stopped: the authorised time limit of {limit_s:g} s was reached.", Status.PARTIAL)
            if proc.poll() is None:
                rss = _tree_rss(proc.pid)
                if rss is None:
                    rss_method = "unavailable (psutil not installed): RAM limit not enforced"
                else:
                    peak = max(peak, rss)
                    if rss > limit_bytes:
                        stopped = "ram"
                        raise TaskError("resource_limit", f"Job stopped: resident memory {rss / 2**20:.0f} MB exceeded the authorised {budget.max_ram_mb} MB.", Status.PARTIAL)
            await asyncio.sleep(poll)
    finally:
        if proc.poll() is None:
            _kill_tree(proc)
        for w in workers:
            w.join(timeout=5)
        for stream in (proc.stdout, proc.stderr):
            try:
                stream.close()
            except OSError:
                pass
    resources = {"elapsed_s": round(time.monotonic() - start, 3), "peak_rss_mb": round(peak / 2**20, 1), "rss_method": rss_method, "stopped": stopped, "isolation": "child_process"}
    try:
        status, data = pickle.loads(out.get("stdout") or b"")
    except Exception as exc:
        raise TaskError("worker_crashed", f"The worker process exited without a result (exit code {proc.returncode}).", Status.PARTIAL) from exc
    if status == "error":
        code = data.get("code") or "worker_error"
        status_value = Status.NEEDS_CLARIFICATION if data.get("status") == Status.NEEDS_CLARIFICATION else Status.PARTIAL
        err = TaskError(code, data["message"] or data["type"], status_value)
        err.resources = resources  # type: ignore[attr-defined]
        raise err
    return {"result": data, "resources": resources}


async def run_job(target: str, payload: Any, budget: ResourceBudget, cancel: asyncio.Event | None = None, seconds: float | None = None) -> dict:
    """Isolated by default; in-process (thread) when the host budget disables isolation."""
    if budget.isolate_training:
        return await run_isolated(target, payload, budget, cancel, seconds)
    if target not in ALLOWED_TARGETS:
        raise TaskError("forbidden_target", "Only QUANTUM's allow-listed job functions can run.", Status.BLOCKED)
    module, func = target.split(":")
    fn = getattr(importlib.import_module(module), func)
    start = time.monotonic()
    limit = float(seconds if seconds is not None else budget.max_train_seconds)
    try:
        out = await asyncio.wait_for(asyncio.to_thread(fn, payload), timeout=limit)
    except TimeoutError as exc:
        raise TaskError("resource_limit", f"Job exceeded the authorised time limit of {limit:g} s (in-process: the worker thread finishes its current fit in the background).", Status.PARTIAL) from exc
    except (TaskError, asyncio.CancelledError):
        raise
    except Exception as exc:
        if hasattr(exc, "code"):  # JobError from a worker: same mapping as the isolated path
            status = Status.NEEDS_CLARIFICATION if str(getattr(exc, "status", "")) == Status.NEEDS_CLARIFICATION else Status.PARTIAL
            raise TaskError(exc.code, str(exc), status) from exc
        raise
    return {"result": out, "resources": {"elapsed_s": round(time.monotonic() - start, 3), "peak_rss_mb": None, "rss_method": "in-process: RAM not isolated", "stopped": None, "isolation": "thread"}}
