"""Reject common credential fields before model use or persistence."""

import re

SECRET = re.compile(
    r"\b(?:password|passwd|cvv|cvc|otp|api[_ -]?key|access[_ -]?token|bank[_ -]?pin|"
    r"account[_ -]?number|routing[_ -]?number|card[_ -]?number|private[_ -]?key)\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-|Bearer\s+)[a-zA-Z0-9_-]{12,}",
    re.I,
)


def sensitive(value):
    if isinstance(value, dict):
        return any(sensitive(k) or sensitive(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(sensitive(v) for v in value)
    if not isinstance(value, str):
        return False
    if SECRET.search(value):
        return True
    # Reject payment-card-shaped text even when the field has an innocuous name.
    for match in re.finditer(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", value):
        digits = [int(d) for d in match[0] if d.isdigit()][::-1]
        if (
            len(set(digits)) > 1
            and sum(d if i % 2 == 0 else (2 * d - 1) % 9 + 1 if d else 0 for i, d in enumerate(digits))
            % 10
            == 0
        ):
            return True
    return False
