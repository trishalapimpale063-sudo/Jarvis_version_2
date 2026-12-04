"""Keep deadlines effective while symbolic or document libraries hold the GIL."""

import asyncio
import base64
import json
import os
from pathlib import Path
import sys

from .schemas import Status, TaskError


async def worker(name, inputs, files):
    if len(files) > 12 or sum(len(b) for b in files.values()) > 6_000_000:
        raise ValueError("Use up to 12 approved documents and 6 MB per task.")
    payload = json.dumps(
        {"tool": name, "inputs": inputs, "files": {k: base64.b64encode(v).decode() for k, v in files.items()}}
    ).encode()
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {"SYSTEMROOT", "SYSTEMDRIVE", "PROGRAMDATA", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL"}
    }
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-B",
        "-m",
        "athena.worker",
        cwd=Path(__file__).resolve().parent.parent,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=env,
    )
    try:
        async with asyncio.timeout(8):
            raw, _ = await proc.communicate(payload)
        if proc.returncode or not raw or len(raw) > 800_000:
            raise TaskError("worker_limit", "Computation exceeded the worker limits.", Status.PARTIAL)
        reply = json.loads(raw)
        if "limit" in reply:
            raise TaskError(
                "worker_limit", "Memory isolation unavailable or resource limit exceeded.", Status.PARTIAL
            )
        if "error" in reply:
            raise ValueError(reply["error"])
        return reply["ok"]
    except TimeoutError as exc:
        raise TaskError(
            "worker_timeout", "This computation reached its eight-second limit.", Status.PARTIAL
        ) from exc
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
