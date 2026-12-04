"""Explicit, host-owned generation capability. Provider bytes remain local after bounded validation."""

import asyncio
import hashlib
import json
from dataclasses import dataclass
from typing import Protocol

from .assets import inspect_asset
from .schemas import Status, TaskError


@dataclass(frozen=True)
class ImageRequest:
    prompt: str
    width: int
    height: int
    references: tuple[tuple[str, bytes], ...]
    cancel: asyncio.Event | None

    @property
    def aspect_ratio(self):
        return self.width / self.height


@dataclass(frozen=True)
class ImageReply:
    png: bytes
    usage: dict


class ImageProvider(Protocol):
    async def generate(self, request: ImageRequest) -> ImageReply: ...


def image_job_id(prompt, dimensions, references):
    """Bind a host review to exact prompt text, dimensions and ordered reference digests."""
    raw = json.dumps([prompt, dimensions, references], ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


async def generate(provider, brief, files, ctx):
    width, height = brief["dimensions"]
    if max(width, height) > 1024 or width * height > 786432:
        raise TaskError(
            "render_budget", "Maximum authorized generation is one image up to 786432 pixels.", Status.BLOCKED
        )
    request = ImageRequest(brief["prompt"], width, height, tuple(files.items()), ctx.cancel)
    async with asyncio.timeout(ctx.model_timeout):
        reply = await provider.generate(request)
    meta = inspect_asset("concept.png", reply.png)
    if (meta["width"], meta["height"]) != (width, height):
        raise ValueError("Image provider returned dimensions that differ from its request.")
    usage = {
        k: v
        for k, v in reply.usage.items()
        if k in ("images", "input_tokens", "output_tokens", "billed_usd")
        and type(v) in (float, int)
        and 0 <= v < 1e9
    }
    return reply.png, usage
