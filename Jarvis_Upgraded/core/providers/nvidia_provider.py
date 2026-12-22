"""core/providers/nvidia_provider.py — NVIDIA Nemotron 3 Ultra: NVIDIA's API catalog (build.nvidia.com), OpenAI-compatible. Calls go through core/llm_router.py."""
from __future__ import annotations

from core.providers import _facade

NAME = "nvidia"
LABEL = "NVIDIA Nemotron 3 Ultra"
KEY_FIELD = "nvidia_api_key"


def available() -> bool:
    return _facade.available(NAME)


def models() -> list[str]:
    return _facade.models(NAME)


def test() -> tuple[bool, str]:
    return _facade.test(NAME)
