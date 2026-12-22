"""
core/safety/redaction.py — take keys, tokens and private keys out of tool output before an AI model sees it.

Adapted from OpenJarvis (https://github.com/open-jarvis/OpenJarvis), src/openjarvis/security/credential_stripper.py and
the secret patterns of src/openjarvis/security/taint.py, Apache License 2.0 (see THIRD_PARTY_NOTICES.md).
Changes for JARVIS: more providers (Google, Anthropic, OpenAI project keys, Telegram, Stripe, AWS secret keys),
whole PEM private-key blocks, and "password = ..." style assignments.
"""
from __future__ import annotations

import re

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----.*?(?:-----END (?:[A-Z]+ )?PRIVATE KEY-----|\Z)", re.S)),
    ("anthropic_key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai_key", re.compile(r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{20,}")),
    ("google_key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("aws_secret_key", re.compile(r"(?i)(aws_secret_access_key\s*[=:]\s*['\"]?)[A-Za-z0-9/+=]{40}")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[0-9A-Za-z\-]{10,}")),
    ("stripe_key", re.compile(r"\b(?:sk|rk)_live_[0-9A-Za-z]{20,}")),
    ("telegram_token", re.compile(r"\b\d{8,10}:AA[0-9A-Za-z_\-]{33}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-.=]{20,}")),
    ("password", re.compile(r"(?i)((?<![A-Za-z0-9])[A-Za-z0-9_]*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)"
                            r"\s*[=:]\s*['\"]?)(?!\[REDACTED)[^\s'\"]{6,}")),
]


def redact(text: str) -> tuple[str, list[str]]:
    """-> (text with secrets replaced by [REDACTED:kind], the kinds found)"""
    if not text or not isinstance(text, str):
        return text, []
    found: list[str] = []
    for label, rx in _PATTERNS:
        def sub(m, label=label):
            found.append(label)
            prefix = m.group(1) if rx.groups else ""
            return f"{prefix}[REDACTED:{label}]"
        text = rx.sub(sub, text)
    return text, sorted(set(found))
