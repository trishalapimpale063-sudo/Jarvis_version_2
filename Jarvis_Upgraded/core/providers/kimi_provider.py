"""core/providers/kimi_provider.py — Kimi K3.1 Pro: Moonshot (platform.moonshot.ai) or NVIDIA's catalog with an nvapi- key, OpenAI-compatible. Calls go through core/llm_router.py."""
from __future__ import annotations

from core.providers import _facade

NAME = "kimi"
LABEL = "Kimi K3.1 Pro"
KEY_FIELD = "kimi_api_key"


def available() -> bool:
    return _facade.available(NAME)


def models() -> list[str]:
    return _facade.models(NAME)


def test() -> tuple[bool, str]:
    return _facade.test(NAME)
