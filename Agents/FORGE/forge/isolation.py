"""A digest-reviewed Python source snapshot and a fixed, optional Docker test adapter."""

import asyncio
import base64
import json
import os
import re
import shutil
import uuid

from .patching import canonical
from .schemas import Status, TaskError
from .workspace import SECRET, digest


def snapshot(ws, idx):
    files = {}
    size = 0
    for path in sorted(idx):
        if path.endswith(".py"):
            raw, _ = ws.source(path)
            size += len(raw)
            if size > 2_000_000 or len(files) >= 200:
                raise ValueError("Isolated test snapshot exceeds 200 Python files or 2 MB.")
            files[path] = raw
    if not files:
        raise ValueError("No Python files to review.")
    hashes = {p: digest(b) for p, b in files.items()}
    return digest(canonical(hashes)), files


HARNESS = """
import base64, json, os, pathlib, sys, unittest
for name,data in json.load(sys.stdin).items():
    path = pathlib.Path('/work') / name
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_bytes(base64.b64decode(data,validate=True))
os.chdir('/work')
sys.path[:0]=['/work','/work/src']
suite=unittest.defaultTestLoader.discover('.',pattern='test*.py')
if suite.countTestCases()==0:
    print('No unittest cases discovered.')
    raise SystemExit(5)
result=unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
"""


class DockerUnittest:
    def __init__(self, image, executable=None, timeout=30):
        if not isinstance(image, str) or not re.fullmatch(r"[a-z0-9./_-]+@sha256:[a-f0-9]{64}", image):
            raise ValueError("Select a locally installed Python image pinned by SHA-256.")
        self.exe = executable or shutil.which("docker")
        if not self.exe or not os.path.isabs(self.exe):
            raise TaskError("docker_missing", "A local Docker executable is required.", Status.BLOCKED)
        self.image = image
        self.timeout = min(120, max(1, timeout))

    async def __call__(self, files):
        name = "forge-test-" + uuid.uuid4().hex
        endpoint = "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"
        base = [self.exe, "--host", endpoint]
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "PATH") if k in os.environ}
        command = [
            *base,
            "run",
            "--name",
            name,
            "--rm",
            "--pull=never",
            "-i",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--memory=192m",
            "--memory-swap=192m",
            "--cpus=1",
            "--pids-limit=48",
            "--user=65534:65534",
            "--ipc=private",
            "--log-driver=none",
            "--tmpfs",
            "/work:rw,noexec,nosuid,nodev,size=16m,mode=1777",
            "--workdir=/work",
            "--entrypoint=python",
            self.image,
            "-I",
            "-S",
            "-B",
            "-c",
            HARNESS,
        ]
        proc = await asyncio.create_subprocess_exec(
            *command,
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        body = json.dumps({p: base64.b64encode(v).decode() for p, v in files.items()}).encode()

        async def feed():
            try:
                proc.stdin.write(body)
                await proc.stdin.drain()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                proc.stdin.close()

        async def collect():
            output = bytearray()
            while chunk := await proc.stdout.read(4096):
                if len(output) + len(chunk) > 32768:
                    raise TaskError(
                        "output_limit", "Isolated test output exceeded its limit.", Status.PARTIAL
                    )
                output.extend(chunk)
            return output.decode(errors="replace")

        try:
            async with asyncio.timeout(self.timeout):
                _, out = await asyncio.gather(feed(), collect())
                code = await proc.wait()
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
                clean = await asyncio.create_subprocess_exec(
                    *base,
                    "rm",
                    "-f",
                    name,
                    env=env,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                try:
                    await asyncio.wait_for(clean.wait(), 5)
                except TimeoutError:
                    clean.kill()
                    await clean.wait()
        status = {0: "passed", 1: "failed", 5: "skipped"}.get(code, "blocked")
        return {
            "runner": "Docker unittest",
            "status": status,
            "returncode": code,
            "output": "[potential credential filtered]" if SECRET.search(out) else out[-5000:],
        }
