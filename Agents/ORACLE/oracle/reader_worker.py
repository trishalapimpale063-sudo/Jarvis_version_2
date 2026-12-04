"""Short-lived parser for PDF and ZIP-based formats. Only byte snapshots cross stdin."""

import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .documents import MAX_BYTES, parse
from .records import Source, Passage


async def parse_document(name, data, uri=None, provider="local"):
    if Path(name).suffix.lower() not in {".pdf", ".docx", ".xlsx"}:
        return await asyncio.to_thread(parse, name, data, uri=uri, provider=provider)
    base = str(Path(__file__).resolve().parent.parent)
    code = "import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('oracle.reader_worker',run_name='__main__')"
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-B",
        "-c",
        code,
        base,
        Path(name).suffix.lower(),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(12):
            raw, _ = await proc.communicate(data)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode or len(raw) > 5_000_000:
        raise ValueError("Document parser failed or exceeded its output limit.")
    value = json.loads(raw)
    if "error" in value:
        raise ValueError(value["error"])
    from urllib.parse import quote

    value.update(
        uri=uri or "doc://approved/" + quote(name, safe="/"),
        title=name,
        provider=provider,
    )
    value["passages"] = [Passage(**p) for p in value["passages"]]
    return Source(**value)


if __name__ == "__main__":
    try:
        source = parse("document" + sys.argv[1], sys.stdin.buffer.read(MAX_BYTES + 1))
        value = asdict(source)
    except ValueError as exc:
        # Parser messages can contain private text. Only expose our static explanations.
        message = str(exc)
        allowed = (
            "PDF extraction requires",
            "Encrypted PDF",
            "No readable passages",
            "Office container",
        )
        value = {
            "error": message
            if message.startswith(allowed)
            else "Unreadable or restricted document."
        }
    except Exception:
        value = {"error": "Unreadable or unsupported document."}
    sys.stdout.buffer.write(json.dumps(value, ensure_ascii=True).encode("ascii"))
