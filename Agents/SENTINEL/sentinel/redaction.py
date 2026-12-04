"""Fail-closed projection for untrusted data, including exception/event payloads."""

MASK = "[REDACTED]"


def redact(value):
    """Keep container shape and primitive counts. Mask all user text, including unknown secrets and keys."""
    if isinstance(value, dict):
        return {f"field_{i}": redact(v) for i, v in enumerate(value.values(), 1)}
    if isinstance(value, (tuple, list)):
        return [redact(v) for v in value]
    if value is None or type(value) is bool:
        return value
    return MASK


def safe_error_message():
    # Do not stringify exceptions. Arguments can contain request bodies or credentials.
    return "Assessment could not complete safely."
