"""Parse approved byte snapshots in a cancellable child with a fixed entry point."""

import asyncio
import json
import sys
from pathlib import Path

from ..schemas import Status, TaskError, strict_json
from .contracts import CCY, STR, Tool, obj

MAX_BYTES = 4 * 1024 * 1024
FILE = {"type": "string", "pattern": "^[a-zA-Z0-9_-]{1,64}$"}
TABULAR = {"file_id": FILE, "sum_column": STR, "currency": CCY, "currency_column": STR}


def parser(kind):
    async def run(args, ctx, prior):
        payload = ctx.files.get(args["file_id"])
        if type(payload) is not bytes:
            raise TaskError(
                "file_grant", "No byte snapshot was approved for that file ID.", Status.BLOCKED
            )
        if not 0 < len(payload) <= MAX_BYTES:
            raise TaskError("file_size", "Approved documents must fit the 4 MiB input limit.")
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "atlas.tools.reader_worker",
            cwd=Path(__file__).resolve().parents[2],
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            **({"creationflags": 0x08000000} if sys.platform == "win32" else {}),
        )
        try:
            async with asyncio.timeout(12):
                data, _ = await proc.communicate(json.dumps([kind, args]).encode() + b"\n" + payload)
        except TimeoutError as exc:
            raise TaskError(
                "parser_timeout", "Document parser exceeded its time limit.", Status.PARTIAL
            ) from exc
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                await proc.wait()
        if proc.returncode or len(data) > 250_000:
            raise TaskError("document_failed", "The document could not be parsed.", Status.PARTIAL)
        result = strict_json(data)
        if "error" in result:
            raise TaskError(result["error"], result["message"], Status(result["status"]))
        return result

    return run


TOOLS = [
    Tool(
        "csv_analyzer",
        "Profile a UTF-8 table and optionally total a currency-labelled column.",
        obj(TABULAR, ["file_id"]),
        parser("csv"),
        "file_read",
    ),
    Tool(
        "spreadsheet_analyzer",
        "Inspect an XLSX sheet and optionally total a currency-labelled column.",
        obj({**TABULAR, "sheet": STR}, ["file_id"]),
        parser("xlsx"),
        "file_read",
    ),
    Tool(
        "document_parser",
        "Extract page-labelled excerpts from an approved text PDF.",
        obj({"file_id": FILE}),
        parser("pdf"),
        "file_read",
    ),
]
