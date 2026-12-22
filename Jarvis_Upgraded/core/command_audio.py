"""A bounded intentional recording inside JarvisLive's single input callback."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic
import numpy as np
from core.delivery import uid

RATE = 16000
LIMIT = 15


@dataclass(frozen=True)
class CommandAudio:
    key: str
    pcm: bytes
    status: str
    ms: float


class CommandCapture:
    def __init__(self):
        self._lock = Lock()
        self.key = ""
        self.active = False
        self.state = "IDLE"
        self._pcm = bytearray()
        self.level = self.first_ms = 0
        self.stream = None

    def begin(self):
        with self._lock:
            if self.active:
                return ""
            self.key = uid()
            self.state = "ARMED"
            self.stream = None
            self.active = True
            self.start = monotonic()
            self.level = self.first_ms = 0
            self._pcm.clear()
            return self.key

    def feed(self, stream, samples, take=None):
        with self._lock:
            if not self.active or self.state == "ERROR" or (take is not None and self.key!=take):
                return
            if self.stream is None:
                self.stream = stream
                self.first_ms = (monotonic()-self.start)*1000
            if (self.stream is not stream or monotonic()-self.start > LIMIT
                    or len(self._pcm) + samples.nbytes > LIMIT*RATE*2):
                self._pcm.clear()
                self.state = "ERROR"
                return
            self.state = "LISTENING"
            self._pcm.extend(samples.tobytes())
            self.level = min(1., float(np.sqrt(np.mean(samples.astype(np.float32)**2)))/2800)

    def preview(self):
        with self._lock:
            return bytes(self._pcm) if self.active and len(self._pcm) >= RATE else b""

    def cancel(self):
        with self._lock:
            self.active = False
            self.key = ""
            self.state = "CANCELLED"
            self._pcm.clear()

    def finish(self, key):
        with self._lock:
            if not self.active or key != self.key:
                return None
            self.active = False
            ms = (monotonic()-self.start)*1000
            raw = bytes(self._pcm)
            self._pcm.clear()
            state = self.state
            self.state = "FINALISING"
        if state == "ERROR" or ms > LIMIT*1000:
            return CommandAudio(key, b"", "interrupted", ms)
        if ms < 180 or len(raw) < 3840:
            return CommandAudio(key, b"", "short" if ms < 350 else "no signal", ms)
        if not np.any(np.frombuffer(raw,dtype="<i2")):
            return CommandAudio(key, b"", "no signal", ms)
        data = clean(raw)
        return CommandAudio(key, data, "speech" if data else "quiet", ms)


def clean(pcm):
    """Find voiced frames even if most of a hold was quiet. Keep the full phrase."""
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if x.size < 1920:
        return b""
    windows = x[:len(x)//320*320].reshape(-1, 320)
    levels = np.sqrt(np.mean((windows - windows.mean(axis=1, keepdims=True))**2, axis=1))
    # A percentile over the whole recording used to erase a short word in a long
    # hold. Require several energetic frames instead of one pop or a loud fan.
    low = float(np.percentile(levels,15))
    high = float(np.partition(levels,-4)[-4])
    if high < 15 or high < low*1.32:
        return b""
    strong = np.flatnonzero(levels >= max(10, min(low*1.8,high*.55)))
    if len(strong)<4:
        return b""
    # Don't distort syllables with frame-by-frame gain changes. Keep quiet
    # consonants, pauses and enough trailing context for the recognizer.
    x = x[max(0,strong[0]-13)*320:(strong[-1]+20)*320]
    x -= np.mean(x)
    gain = min(24., 2600./high, 30000./max(1.,float(np.max(np.abs(x)))))
    if gain>1:
        x *= gain
    return np.clip(x,-32768,32767).astype("<i2").tobytes()
