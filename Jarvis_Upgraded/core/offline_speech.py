"""Local Windows speech for Ollama. Only consumes existing gated audio in memory."""
import os
from pathlib import Path
import subprocess
import threading

# A static script receives raw 16 kHz PCM over stdin. No shell interpolation,
# clipboard, temp audio file, network recognizer, or extra microphone is used.
_RECOGNIZE = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
$audio = [System.IO.MemoryStream]::new()
try {
    [Console]::OpenStandardInput().CopyTo($audio)
    $audio.Position = 0
    $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,
        [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
        [System.Speech.AudioFormat.AudioChannel]::Mono)
    $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    $engine.SetInputToAudioStream($audio, $format)
    $result = $engine.Recognize([TimeSpan]::FromSeconds(3))
    if ($result -and $result.Confidence -ge 0.46) {
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        [Console]::Write($result.Text)
    }
} finally {
    $engine.Dispose()
    $audio.Dispose()
}
"""


_COMMANDS = r"""
$actions = [System.Speech.Recognition.Choices]::new([string[]]@("open","launch","start"))
    $apps = [System.Speech.Recognition.Choices]::new([string[]]@("calculator","chrome","notepad","file explorer","my coding folder","my college profile"))
    $open = [System.Speech.Recognition.GrammarBuilder]::new($actions)
    $open.Append($apps)
    $engine.LoadGrammar([System.Speech.Recognition.Grammar]::new($open))
    $controls = [System.Speech.Recognition.Choices]::new([string[]]@("stay quiet","stop speaking","silent mode","mute yourself","stop listening","cancel task","pause music"))
    $engine.LoadGrammar([System.Speech.Recognition.Grammar]::new([System.Speech.Recognition.GrammarBuilder]::new($controls)))
    $browser = [System.Speech.Recognition.GrammarBuilder]::new("open chrome with my")
    $browser.Append([System.Speech.Recognition.Choices]::new([string[]]@("college","business","personal","work","school","first","second","third")))
    $browser.Append("profile")
    $tail = [System.Speech.Recognition.GrammarBuilder]::new("and find my")
    $tail.Append([System.Speech.Recognition.Choices]::new([string[]]@("physics","math","maths","biology","history","chemistry","science","english","class","school","coding")))
    $tail.Append("notes")
    $browser.Append($tail,0,1)
    $engine.LoadGrammar([System.Speech.Recognition.Grammar]::new($browser))
"""
_BAR = _RECOGNIZE.replace("$engine.SetInputToAudioStream",_COMMANDS+"\n    $engine.SetInputToAudioStream").replace(
    "[Console]::Write($result.Text)", "[Console]::Write([string][int]($result.Confidence*100) + ' ' + $result.Text)")


def command(pcm):
    result=transcribe(pcm,bar=True)
    score,_,words=result.partition(" ")
    return words, int(score) if score.isdecimal() else 0


def transcribe(pcm: bytes, *, bar=False) -> str:
    if os.name != "nt" or not 3200 <= len(pcm) <= 16 * 32000:
        return ""
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", _BAR if bar else _RECOGNIZE],
                            input=pcm, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=12)
    if result.returncode:
        raise RuntimeError("Windows offline speech recognition is unavailable")
    return result.stdout.decode("utf-8-sig", errors="replace").strip()


def _select_voice(voice, language):
    """Match the primary Windows language ID, including regional English voices."""
    primary = {"English": 9, "Hindi": 57, "Kannada": 75}[language]
    for token in voice.GetVoices():
        for code in token.GetAttribute("Language").split(";"):
            try:
                if int(code, 16) & 0x3ff == primary:
                    voice.Voice = token
                    return True
            except ValueError:
                continue
    return False


def speak(text: str, stop: threading.Event):
    """Use a matching installed voice. SPF_IS_NOT_XML keeps response text literal."""
    from core import languages
    import pythoncom
    from win32com.client import Dispatch
    pythoncom.CoInitialize()
    try:
        voice = Dispatch("SAPI.SpVoice")
        if stop.is_set():
            return
        text = languages.checked(text)
        selected = languages.language(text)
        if not _select_voice(voice, selected):
            if selected == "English" or not _select_voice(voice, "English"):
                return
            text = f"Your {selected} answer is on screen. That voice isn't installed offline."
        voice.Speak(text, 1 | 16)
        while not voice.WaitUntilDone(60):
            if stop.is_set():
                voice.Speak("", 1 | 2 | 16)
                return
    finally:
        pythoncom.CoUninitialize()


class Utterance:
    """Discard an interrupted, stale or overlong recording instead of mixing turns."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.pcm = bytearray()
        self.expired = False

    def feed(self, packet):
        if packet.get("type") == "vad_end":
            result = bytes(self.pcm) if not self.expired else b""
            self.reset()
            return result
        data = packet.get("data", b"")
        if len(self.pcm) + len(data) > 16 * 32000:
            self.expired = True
            self.pcm.clear()
        if not self.expired:
            self.pcm.extend(data)
        return None
