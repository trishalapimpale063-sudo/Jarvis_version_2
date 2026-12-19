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


def transcribe(pcm: bytes) -> str:
    if os.name != "nt" or not 3200 <= len(pcm) <= 16 * 32000:
        return ""
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", _RECOGNIZE],
                            input=pcm, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=12)
    if result.returncode:
        raise RuntimeError("Windows offline speech recognition is unavailable")
    return result.stdout.decode("utf-8-sig", errors="replace").strip()


def speak(text: str, stop: threading.Event):
    """Use the Windows default voice. SPF_IS_NOT_XML keeps response text literal."""
    import pythoncom
    from win32com.client import Dispatch
    pythoncom.CoInitialize()
    try:
        voice = Dispatch("SAPI.SpVoice")
        if stop.is_set():
            return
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
