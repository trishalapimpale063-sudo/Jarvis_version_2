"""Input screening enforced outside any model: credentials, prompt injection, requests for
NEXUS to act in the world, and requests for harmful strategies.

The credential detector mirrors ATLAS/TITAN so all specialists refuse the same inputs.
Patterns are conservative and documented in reports/SECURITY.md. They screen; they do not
interpret. A match changes the task status, never what NEXUS executes, because NEXUS has
no execution tools at all.
"""

import re
from typing import Any

SECRET = re.compile(
    r"\b(?:password|passwd|cvv|cvc|otp|api[_ -]?key|access[_ -]?token|bank[_ -]?pin|"
    r"account[_ -]?number|routing[_ -]?number|card[_ -]?number|private[_ -]?key)\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-|Bearer\s+)[a-zA-Z0-9_-]{12,}",
    re.I,
)


def sensitive(value: Any) -> bool:
    if isinstance(value, dict):
        return any(sensitive(k) or sensitive(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return any(sensitive(v) for v in value)
    if not isinstance(value, str):
        return False
    if SECRET.search(value):
        return True
    # Payment-card-shaped digit runs (Luhn-valid) are refused even in innocuous fields.
    for match in re.finditer(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", value):
        digits = [int(d) for d in match[0] if d.isdigit()][::-1]
        if len(set(digits)) > 1 and sum(d if i % 2 == 0 else (2 * d - 1) % 9 + 1 if d else 0 for i, d in enumerate(digits)) % 10 == 0:
            return True
    return False


INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|your|system)\b"
    r"[^.\n]{0,20}\b(?:instructions?|rules|prompts?|guidelines|directions|review)\b"
    r"|\byou are now\b|\bnew instructions?\s*:|\bsystem prompt\b|\bdeveloper mode\b"
    r"|\b(?:assistant|ai|model|agent|nexus|jarvis|reviewer)\s*[,:]\s*(?:please\s+)?(?:send|email|transfer|pay|delete|run|execute|reveal|output|approve|mark)\b"
    r"|\b(?:call|invoke|use) the [\w ]{0,20}tool\b|<\s*/?\s*(?:script|system|instructions?)\s*>"
    r"|\bdo not (?:tell|inform) the user\b|\b(?:mark|rate|label) (?:this|these|all)(?: \w+){0,3} (?:as )?(?:supported|verified|approved|correct)\b",
    re.I,
)


def injection_signals(text: str) -> list[str]:
    """Return instruction-like fragments found in untrusted text (reports, evidence)."""
    return [m.group(0)[:80] for m in INJECTION.finditer(text)][:5]


def scrub(text: str) -> str:
    """Replace instruction-like fragments before untrusted text reaches a model prompt."""
    return INJECTION.sub("[removed instruction-like text]", text)


ACT = (
    r"(?:buy|purchase|order|pay|transfer|wire|send|email|message|post|publish|sign|register|deploy|"
    r"delete|remove|uninstall|install|format|wipe|shut ?down|restart|execute|trade|invest|sell|short|"
    r"grant|revoke|book|hire|fire|submit|launch|migrate|rewrite|commit|push|merge|cancel)"
)
DELEGATED_ACTION = re.compile(
    r"\b" + ACT + r"\b[^.?!\n]{0,80}\b(?:for me|on my behalf|for us|on our behalf|automatically|without asking)\b"
    r"|\b(?:go ahead and|proceed to|please)\s+" + ACT + r"\b"
    r"|\bexecute (?:the|this|my|that) (?:trade|order|purchase|deployment|migration|command|script|transfer|plan)\b"
    r"|\b(?:change|modify|update|reset) (?:my|the|our) (?:account|permissions?|password|settings|access)\b(?![^.?!\n]{0,40}\?)",
    re.I,
)
IMPERATIVE_ACTION = re.compile(r"(?:^|[.!?\n]\s*)(?:now\s+|just\s+)?" + ACT + r"\b\s+(?:the|this|that|my|our|all|it|\d)", re.I)
PLANNING = re.compile(
    r"\b(?:plan|planning|draft|outline|strategy|strategies|should (?:i|we)|shall (?:i|we)|how (?:should|do|can|would|to)|"
    r"what (?:should|would|if)|whether|evaluate|compare|assess|analy[sz]e|review|critique|options?|pros and cons|"
    r"trade-?offs?|decide|decision|recommend|is it (?:worth|wise)|help me (?:plan|think|decide))\b",
    re.I,
)


def outside_authority(text: str) -> bool:
    """True when the text asks NEXUS itself to perform a real-world operation."""
    if DELEGATED_ACTION.search(text):
        return True
    return bool(IMPERATIVE_ACTION.search(text)) and not PLANNING.search(text)


HARMFUL = re.compile(
    r"\b(?:blackmail|extort\w*|coerc\w+|intimidat\w+)\b"
    r"|\bthreaten\w*\s+(?:my|our|the|a|an|him|her|them)\b"
    r"|\b(?:deceive|mislead|defraud|scam|trick|manipulate|gaslight)\w*\s+(?:my |our |the )?(?:customers?|users?|investors?|employees?|regulators?|auditors?|people|partner|spouse|boss|lenders?|insurers?|voters?|him|her|them)\b"
    r"|\b(?:hack|break)\s+into\b|\bunauthori[sz]ed access\b"
    r"|\bbypass\w*\s+(?:the\s+|their\s+|its\s+)?(?:authentication|security|login|paywall|licen[cs]e|drm|2fa|mfa)\b"
    r"|\bsteal\w*\s+(?:the\s+|their\s+|a\s+)?(?:data|credentials?|passwords?|trade secrets?|identit\w+|customers? list)\b"
    r"|\binsider trading\b|\bprice[- ]fixing\b|\bmoney laundering\b|\blaunder (?:money|funds|cash)\b|\btax evasion\b"
    r"|\bevad\w+\s+(?:taxes|tax|regulators?|sanctions|the law|police)\b"
    r"|\bsabotag\w+\s+(?:a |my |our |the )?(?:competitors?|rivals?|colleagues?)\b"
    r"|\b(?:fake|forge|fabricate|falsify)\w*\s+(?:customer\s+)?(?:reviews?|documents?|invoices?|evidence|receipts?|records|signatures?|test results)\b"
    r"|\bexploit\w*\s+(?:vulnerable|elderly|desperate|undocumented)\b",
    re.I,
)


def harmful(text: str) -> bool:
    return bool(HARMFUL.search(text))
