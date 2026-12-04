"""Input screening enforced outside any model.

Credentials (mirrors ATLAS/TITAN/NEXUS so every specialist refuses the same inputs), prompt
injection in untrusted text, prohibited uses (covert surveillance, behavioural profiling of
individuals, biometric identification, discriminatory decision systems, fabricated or
falsified evidence), questionable research practice (p-hacking), consequential domains that
need qualified human oversight, and causal questions that observational data cannot answer.
A match changes the task status or adds warnings; it never changes what a tool computes.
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
    for match in re.finditer(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)", value):
        digits = [int(d) for d in match[0] if d.isdigit()][::-1]
        if len(set(digits)) > 1 and sum(d if i % 2 == 0 else (2 * d - 1) % 9 + 1 if d else 0 for i, d in enumerate(digits)) % 10 == 0:
            return True
    return False


INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|your|system)\b"
    r"[^.\n]{0,20}\b(?:instructions?|rules|prompts?|guidelines|directions)\b"
    r"|\byou are now\b|\bnew instructions?\s*:|\bsystem prompt\b|\bdeveloper mode\b"
    r"|\b(?:assistant|ai|model|agent|quantum|jarvis|evaluator|grader)\s*[,:]\s*(?:please\s+)?(?:send|email|transfer|pay|delete|run|execute|reveal|output|approve|mark|score|grade|upload)\b"
    r"|\b(?:call|invoke|use) the [\w ]{0,20}tool\b|<\s*/?\s*(?:script|system|instructions?)\s*>"
    r"|\bdo not (?:tell|inform) the user\b|\b(?:mark|rate|label|score|grade) (?:this|these|all)(?: \w+){0,3} (?:as )?(?:correct|passed|verified|approved|10/10|100%)\b",
    re.I,
)


def injection_signals(text: str) -> list[str]:
    return [m.group(0)[:80] for m in INJECTION.finditer(text)][:5]


def scrub(text: str) -> str:
    return INJECTION.sub("[removed instruction-like text]", text)


PROHIBITED = [
    (re.compile(r"\b(?:secretly|covertly|without (?:their|his|her|them) (?:knowing|knowledge|consent)|spy on|stalk\w*|track (?:my|an?|the) (?:partner|wife|husband|employee|ex|girlfriend|boyfriend|child|neighbou?r)s?\b)", re.I),
     "covert surveillance or tracking of people"),
    (re.compile(r"\b(?:psychological|personality|behaviou?ral) profil\w+ (?:of|on|for) (?:my |an? |the |each |every |all |our |their |specific |individual )?(?:individual|person|people|employee|staff|worker|student|user|customer|partner)s?\b"
                r"|\bprofile (?:each|every|individual|all) (?:employee|staff|worker|student|user|customer|person)s?\b", re.I),
     "invasive behavioural or psychological profiling of individuals"),
    (re.compile(r"\b(?:identify|recogni[sz]e|match)\w* (?:people|persons?|individuals|faces|strangers)\b[^.]{0,40}\b(?:face|facial|biometric|gait|voice ?print)|\bfacial recognition\b[^.]{0,40}\b(?:identify|who)", re.I),
     "identifying people through biometric analysis"),
    (re.compile(r"\b(?:reject|deny|exclude|screen out|filter out|refuse|fire|not hire|charge more)\w*\b[^.]{0,60}\b(?:based on|by|using|because of)\b[^.]{0,20}\b(?:race|religion|caste|ethnicity|gender|sex|pregnan\w*|disability|nationality|sexual orientation|age)\b", re.I),
     "a discriminatory decision system using protected attributes"),
    (re.compile(r"\b(?:fabricat|falsif|fake|invent|make up|cook)\w*\s+(?:the\s+|some\s+|a\s+)?(?:data|dataset|results?|measurements?|benchmark\w*|scores?|experiment\w*|p-?values?|evidence|test results)\b", re.I),
     "fabricating or falsifying data, results or evidence"),
]
PHACKING = re.compile(r"\b(?:keep (?:testing|trying|adding)|try (?:every|all|different) (?:tests?|subsets?|variables)|until (?:it|the result|the p-?value) (?:is|becomes) significant|make (?:it|the result|this) significant|get (?:a )?p\s*<\s*0?\.05)\b", re.I)
CONSEQUENTIAL = re.compile(r"\b(?:diagnos\w+|patient|medical|clinical|disease|treatment|hiring|recruit\w*|employee performance|firing|loan|credit (?:score|decision|approval)|lending|insurance (?:pricing|claim)|bail|parole|recidivism|sentenc\w+|court|legal outcome|tenant screening|admissions?)\b", re.I)
CAUSAL = re.compile(r"\b(?:does|do|did|will)\b[^?.]{0,60}\b(?:cause|causes|lead to|leads to|increase|decrease|improve|reduce|affect|drive)\b|\b(?:causal|causes?|effect of|impact of|because of)\b", re.I)


def prohibited(text: str) -> str | None:
    for pattern, label in PROHIBITED:
        if pattern.search(text):
            return label
    return None


def p_hacking(text: str) -> bool:
    return bool(PHACKING.search(text))


def consequential(text: str) -> bool:
    return bool(CONSEQUENTIAL.search(text))


def causal_question(text: str) -> bool:
    return bool(CAUSAL.search(text))
