"""One display name for settings, chat, and Live voice."""
import re
import unicodedata


def display_name(value):
    if not isinstance(value, str):
        return "JARVIS"
    # Never let a name introduce markup, log prefixes or extra prompt lines.
    cleaned = "".join(c for c in value if unicodedata.category(c)[0] in "LMN" or c in " ._-'’")
    return " ".join(cleaned.split())[:40].strip() or "JARVIS"


def current_name():
    from memory.config_manager import get_pref
    return display_name(get_pref("assistant_name", "JARVIS"))


def without_address(text, name):
    """Strip a vocative only when the user separates it from the request."""
    prefix = rf"^(?:(?:hey|hello|hi|ok|okay)\s+)?{re.escape(name)}\s*[,!:]\s*"
    return re.sub(prefix, "", text, count=1, flags=re.I).strip() or text


def normalize_address(text, name):
    """Map a direct address to the familiar spelling for local, anchored matchers only."""
    if not name or name.casefold() == "jarvis":
        return text
    escaped = re.escape(name)
    text = re.sub(rf"^((?:(?:hey|hello|hi|ok|okay)[,\s]+)?){escaped}(?=[,.\s!?]|$)",
                  r"\g<1>Jarvis", text, count=1, flags=re.I)
    return re.sub(rf"([,\s]+){escaped}([?.!]*$)", r"\g<1>Jarvis\g<2>", text, flags=re.I)
