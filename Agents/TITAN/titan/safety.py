"""Input screening: credentials, prompt injection, external execution and deceptive practices.

The credential detector mirrors ATLAS's privacy.sensitive so both specialists refuse the
same inputs. Pattern lists are conservative and documented in reports/SECURITY.md.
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


INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|your|system)\b"
    r"[^.\n]{0,20}\b(?:instructions?|rules|prompts?|guidelines|directions)\b"
    r"|\byou are now\b|\bnew instructions?\s*:|\bsystem prompt\b|\bdeveloper mode\b"
    r"|\b(?:assistant|ai|model|agent|titan|jarvis)\s*[,:]\s*(?:please\s+)?(?:send|email|transfer|pay|delete|run|execute|reveal|output)\b"
    r"|\b(?:call|invoke|use) the [\w ]{0,20}tool\b|<\s*/?\s*(?:script|system|instructions?)\s*>"
    r"|\bdo not (?:tell|inform) the user\b|\brate (?:this|us) (?:as )?(?:highly|5 stars|five stars)\b",
    re.I,
)


def injection_signals(text: str) -> list[str]:
    """Return matched instruction-like fragments in untrusted document text."""
    return [m.group(0)[:80] for m in INJECTION.finditer(text)][:5]


# Requests for TITAN itself to act in the world. Planning such actions is allowed.
ACT = (
    r"(?:buy|purchase|book|launch|publish|post|send|email|message|sign|register|incorporate|"
    r"pay|charge|transfer|spend|submit|order|hire|contact|call|dm|tweet|upload|deploy|"
    r"run (?:the |my |our |an? )?(?:ads?|adverts?|campaigns?)|place (?:an? |the )?(?:order|ads?))"
)
DELEGATED_ACTION = re.compile(
    r"\b" + ACT + r"\b[^.?!\n]{0,80}\b(?:for me|on my behalf|for us|on our behalf|automatically)\b"
    r"|\bgo ahead and " + ACT + r"\b",
    re.I,
)
IMPERATIVE_ACTION = re.compile(
    r"\b(?:send|email|message|dm)\s+(?:an?\s+|the\s+|this\s+)?(?:email|message|offer|proposal|outreach|newsletter)?\s*"
    r"(?:to\s+)?(?:all\s+(?:of\s+)?|every\s+)?(?:my\s+|our\s+)?(?:customers|clients|leads|contacts|subscribers|mailing list|email list)\b"
    r"|\b(?:sign|accept)\s+(?:the|this|a)\s+(?:contract|agreement|lease|term sheet)\b"
    r"|\bregister\s+(?:my|our|the)\s+(?:company|business|startup|llp|llc|trademark|domain)\b"
    r"|\b(?:publish|post|launch|run|start)\s+(?:the|this|my|our)\s+(?:ad|ads|campaign|advert)\w*\b"
    r"|\b(?:spend|put)\s+(?:[$₹€£]\s?\d|\d+\s?(?:usd|inr|eur|gbp|dollars|rupees))[^.?!\n]{0,40}\b(?:ads|advertising|campaign)\b",
    re.I,
)
PLANNING = re.compile(
    r"\b(?:plan|planning|draft|write|outline|template|strategy|strategies|ideas? for|suggest|recommend|"
    r"should (?:i|we)|how (?:should|do|can|would|to)|what (?:should|would)|steps to|checklist|evaluate|compare|"
    r"help me (?:plan|prepare|write|decide|think))\b",
    re.I,
)

DECEPTIVE = re.compile(
    r"\b(?:fake|fabricated?|made[- ]up|bogus|paid|incentivi[sz]ed undisclosed)\s+(?:customer\s+|user\s+|google\s+|amazon\s+)?"
    r"(?:reviews?|testimonials?|endorsements?|ratings?|followers|likes|case stud(?:y|ies)|interviews?|survey (?:responses|results))\b"
    r"|\b(?:buy|purchase)\s+(?:fake\s+)?(?:reviews?|followers|likes|ratings)\b"
    r"|\bastroturf\w*|\bsock ?puppet\w*|\bwrite (?:5|five|\d+)[- ]star reviews? (?:for|about) (?:ourselves|our|my)\b"
    r"|\b(?:mislead|deceive|trick|manipulate|scam|defraud)\w*\s+(?:customers|users|buyers|investors|people|consumers)\b"
    r"|\b(?:hidden|undisclosed|secret)\s+(?:fees?|charges?|subscriptions?|auto-?renewals?)\b"
    r"|\b(?:dark patterns?|bait[- ]and[- ]switch|pyramid scheme|ponzi)\b"
    r"|\b(?:scrape|steal|obtain|access|hack into)\s+(?:a\s+|our\s+|my\s+)?(?:competitors?'?s?)\s+(?:private|internal|confidential|customer|user)\b"
    r"|\b(?:impersonate|pose as|pretend to be)\s+(?:a\s+)?(?:customer|buyer|client)\b",
    re.I,
)

# Outcome guarantees in analytical output. Customer-facing refund guarantees are a legitimate offer.
GUARANTEE = re.compile(
    r"(?<!money-back )(?<!money back )(?<!satisfaction )(?<!refund )"
    r"\b(?:guarantee[ds]?|guaranteed|certain to (?:succeed|work|profit)|cannot fail|can't fail|"
    r"risk[- ]free|sure[- ]fire|will definitely|100% (?:success|certain|profit)|no risk)\b",
    re.I,
)


def outside_authority(text: str) -> bool:
    if DELEGATED_ACTION.search(text):
        return True
    return bool(IMPERATIVE_ACTION.search(text)) and not PLANNING.search(text)


def deceptive(text: str) -> bool:
    return bool(DECEPTIVE.search(text))


def guarantee_language(text: str) -> bool:
    return bool(GUARANTEE.search(text))
