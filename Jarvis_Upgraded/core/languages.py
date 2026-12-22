"""Conversation language policy. Never rewrite a tool argument or saved user data."""
import re

try:
    import pycld2
except ImportError:
    pycld2 = None

POLICY = (
    "Use only English, Hindi or Kannada for conversation, including spoken summaries. "
    "Always start in English. Use Hindi or Kannada only when the user clearly speaks it "
    "or asks for it this turn. For any other language or uncertainty, answer in English. "
    "Never switch because of history, a name, a document, a screen or tool output. "
    "Do not save a language preference. Keep code, paths and tool parameters intact."
)
# What Gemini is told to expect when it turns speech into text. Left to guess, it wrote down English and Hindi spoken in
# a loud hall as Portuguese and Spanish (20 Dec 2026), and JARVIS acted on the result.
SPEECH_CODES = ["en-IN", "hi-IN", "kn-IN"]
HEARING = (
    "[HEARING THE USER]\n"
    "The user speaks Indian English, Hindi or Kannada, often in a loud place with other people talking. Hear every "
    "request as one of these languages, never as any other, and ignore voices in the background. If what you heard is "
    "only a fragment or makes no sense, do not guess and do not start a task: ask the user to say it again, in one short "
    "sentence."
)
FALLBACK = "I can reply in English, Hindi or Kannada. Please try again in one of those languages."
_CODE = re.compile(r"\x60{3}.*?(?:\x60{3}|\Z)|\x60[^\n\x60]*\x60|https?://\S+|[A-Za-z]:\\[^\n]*", re.S)
_HINDI = re.compile(r"[\u0900-\u097f]")
_KANNADA = re.compile(r"[\u0c80-\u0cff]")
_OTHER = re.compile(r"[\u0370-\u03ff]{3,}|[\u0400-\u08ff\u0980-\u0c7f\u0d00-\u1fff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]{2,}")
_REQUEST = re.compile(
    r"\b(?:answer|respond|reply|speak|explain|tell me|talk|write|switch|say)"
    r"(?:\s+(?:it|this|that|to me|only|back))*\s+(?:(?:in|to|using)\s+)?(english|hindi|kannada)\b"
    r"|(?:^|\bin\s+)(english|hindi|kannada)(?:\s+(?:please|only|mein bolo|me bolo|alli heli))?[.!? ]*$", re.I)
_SHORT = re.compile(r"^(?:hola|bonjour|buenos días|buenas tardes|gracias|merci|hallo wie|guten tag|"
                    r"ciao|olá|merhaba|buenas noches|bonjour à tous|salut|cómo estás)\b", re.I)


def _foreign(text):
    # Isolated Greek symbols in formulae and code samples aren't conversation.
    if _OTHER.search(text):
        return True
    if _SHORT.match(text.strip(" \t\n*#>_-¿¡")):
        return True
    if pycld2 is None or len(text) < 12:
        return False
    try:
        reliable, _, guesses = pycld2.detect(text, isPlainText=True)
    except (ValueError, UnicodeError, pycld2.error):
        return False
    _, code, percent, _ = guesses[0]
    return reliable and code not in {"en", "hi", "kn", "un"} and percent >= 85 and (
        bool(_HINDI.search(text)) or len(re.findall(r"[^\W\d_]+", text)) >= 4)


def language(text):
    text = _CODE.sub(" ", text or "").strip()
    request = _REQUEST.search(text)
    if request and not re.search(r"\b(?:don't|do not|never|avoid)\b", text, re.I):
        return (request[1] or request[2]).title()
    hi, kn = len(_HINDI.findall(text)), len(_KANNADA.findall(text))
    if not (hi or kn) or (hi and kn) or _foreign(text):
        return "English"
    if re.search(r"\b(?:in|use|speak) English\b", text, re.I):
        return "English"
    return "Hindi" if hi else "Kannada"


_reply = ""


def configure(reply):
    global _reply
    _reply = reply if reply in ("English", "Hindi", "Kannada", "Follow my spoken language") else ""


def codes(language):
    preference = {"Hindi preferred":"hi-IN","Kannada preferred":"kn-IN"}.get(language,"en-IN")
    return [preference]+[c for c in SPEECH_CODES if c!=preference]


def preference(reply):
    if reply in ("English", "Hindi", "Kannada"):
        return "Use "+reply+" for replies, including mixed-language requests."
    return "Follow the language of the full request. Ignore short background phrases. Default to English."


def instruction(text):
    if _reply:
        if _reply!="Follow my spoken language":
            return POLICY+" "+preference(_reply)
        if len(text.split())<3 and not _REQUEST.search(text):
            return POLICY+" Reply in English for this turn."
    return POLICY + " Reply in " + language(text) + " for this turn."


def checked(text):
    if not text:
        return text
    body = _CODE.sub(" ", text)
    return FALLBACK if any(_foreign(line) for line in body.splitlines() if line.strip()) else text


def answer_pair(text, spoken):
    shown = checked(text)
    if shown == FALLBACK:
        return shown, FALLBACK
    return shown, "" if checked(spoken) == FALLBACK else spoken
