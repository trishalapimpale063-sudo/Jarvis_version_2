"""Optional local voice match for the command bar: one extra confidence signal, never a lock.

You enrol by holding the shortcut and saying a few sentences. What is kept is a short summary of how
your voice sounds: its typical pitch and the shape of its resonances (about 120 numbers in
config/voice_print.json). Recordings are never written to disk.

A command whose voice is clearly unlike the enrolled one is not run straight away: the bar shows the
transcript and waits for Enter. That is the whole effect. A mismatch never blocks you, a match never
approves anything that would otherwise need confirmation, and stop or cancel phrases work for anyone.

How it compares voices, and why only two measurements:
  * Pitch: the median of the voice's fundamental frequency.
  * Vocal-tract length: a longer or shorter vocal tract moves every resonance by the same ratio. On a
    log-frequency axis that is a sideways shift of the spectral envelope, estimated by cross-correlation.
Both survive fan noise and room echo far better than spectrum statistics, which in testing on
21 Dec 2026 learned the room instead of the person (the first version rejected its owner 62% of the time).

This is signal processing, not a trained speaker model. It separates voices with a clearly different
pitch or vocal-tract length. Two people of similar pitch and build will match each other, and it is not
security: a recording of your voice would pass.
"""
from datetime import date
import json
from pathlib import Path

import numpy as np

PATH = Path(__file__).resolve().parents[1] / "config" / "voice_print.json"
RATE = 16000
SAMPLES = 4                  # enrolment takes
PHRASES = ("Open my coding folder and show me today's files.",
           "Jarvis, what is the weather like this evening?",
           "Play some music and turn the volume down a little.",
           "Remind me in ten minutes to call home.")
MIN_FRAMES = 30              # about 0.3 s of voiced speech; shorter takes give no verdict
GRID = 120                   # log-frequency points from 250 Hz to 5 kHz, 2.55% apart
STEP = np.log(5000 / 250) / (GRID - 1)
MAX_SHIFT = 10               # search +-10 points, about +-29%
PITCH_LIMIT = 0.32           # natural-log pitch gap (~5.5 semitones) that alone marks a different voice
SHIFT_FLOOR = 2.6            # smallest vocal-tract threshold in grid points (~6.8%)
_FREQS = 250 * np.exp(STEP * np.arange(GRID))


def _frames(x, size, hop=160):
    count = 1 + (len(x) - size) // hop
    if count < 1:
        return np.zeros((0, size), np.float32)
    return x[np.arange(size)[None, :] + hop * np.arange(count)[:, None]]


def _smooth(v, width):
    pad = np.pad(v, width // 2, mode="edge")
    c = np.cumsum(np.concatenate([[0.], pad]))
    return (c[width:] - c[:-width]) / width


def _contrast(envelope):
    """Keep the resonance pattern; drop overall level and tilt, which change with distance and noise."""
    v = envelope - _smooth(envelope, 31)
    return (v - v.mean()) / (v.std() + 1e-6)


def features(pcm):
    """Per-utterance voice summary, or None when there is too little voiced speech to judge."""
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if x.size < RATE // 2:
        return None
    frames = _frames(x - x.mean(), 640)                 # 40 ms windows every 10 ms
    if not len(frames):
        return None
    frames = frames - frames.mean(axis=1, keepdims=True)
    spec = np.fft.rfft(frames * np.hanning(640), 1280)
    power = np.abs(spec) ** 2
    ac = np.fft.irfft(power, 1280)[:, :RATE // 70 + 1]
    energy = ac[:, 0] + 1e-9
    lo, hi = RATE // 400, RATE // 70                    # pitch between 70 and 400 Hz
    # Strongest lag. An occasional octave error is absorbed by taking the median over all frames; a
    # "shortest lag within 90%" guard was tried on 21 Dec 2026 and made the simulated results worse.
    lag = lo + np.argmax(ac[:, lo:hi], axis=1)
    peak = ac[np.arange(len(ac)), lag] / energy
    loud = 10 * np.log10(energy)
    voiced = (peak > .45) & (loud > max(np.percentile(loud, 90) - 25, loud.max() - 35))
    if voiced.sum() < MIN_FRAMES:
        return None
    f0 = np.log(RATE / lag[voiced])
    # Spectral envelope without the pitch harmonics: keep quefrencies under 1.5 ms (cepstral smoothing).
    cep = np.fft.irfft(np.log(power[voiced] + 1e3), 1280)
    cep[:, 24:1280 - 23] = 0
    envelope = np.fft.rfft(cep, 1280).real.mean(axis=0)
    q1, q3 = np.percentile(f0, (25, 75))
    return {"envelope": _contrast(np.interp(_FREQS / (RATE / 1280), np.arange(641), envelope)),
            "pitch": float(np.median(f0)), "spread": float(q3 - q1), "frames": int(voiced.sum())}


def shift(reference, voice):
    """Grid points the voice's resonances sit above (+) or below (-) the reference's, and the match quality."""
    a, b = np.asarray(reference), np.asarray(voice)
    scores = []
    for s in range(-MAX_SHIFT, MAX_SHIFT + 1):
        x, y = (a[:GRID - s], b[s:]) if s >= 0 else (a[-s:], b[:GRID + s])
        scores.append(float(np.corrcoef(x, y)[0, 1]))
    i = int(np.argmax(scores))
    best = float(i - MAX_SHIFT)
    if 0 < i < len(scores) - 1:                         # parabolic refinement between grid points
        l, m, r = scores[i - 1:i + 2]
        bend = l - 2 * m + r
        best += .5 * (l - r) / bend if bend < 0 else 0
    return best, scores[i]


def _pool(takes):
    weights = np.array([t["frames"] for t in takes], float)
    weights /= weights.sum()
    pitches = np.array([t["pitch"] for t in takes])
    # spread: how much the owner's typical pitch moves between sentences. Intonation inside a sentence
    # is far wider and, used here, let male and female voices match (8% of trials on 21 Dec 2026).
    return {"envelope": _contrast(weights @ np.array([t["envelope"] for t in takes])),
            "pitch": float(weights @ pitches), "spread": float(pitches.std())}


def build(takes):
    """Turn enrolment summaries into the stored print. Thresholds widen with the owner's own variation."""
    takes = [t for t in takes if t]
    if len(takes) < 3:
        raise ValueError("Need at least three clear recordings.")
    model = _pool(takes)
    own = [abs(shift(_pool(takes[:i] + takes[i + 1:])["envelope"], t["envelope"])[0]) for i, t in enumerate(takes)]
    return {"version": 2, "created": date.today().isoformat(), "samples": len(takes),
            "envelope": [round(float(v), 4) for v in model["envelope"]],
            "pitch": round(model["pitch"], 4), "spread": round(model["spread"], 4),
            "shift_limit": round(max(SHIFT_FLOOR, 2 * max(own)), 3)}


def measure(voice, print_):
    moved, quality = shift(print_["envelope"], voice["envelope"])
    return {"shift": round(moved, 2), "quality": round(quality, 3),
            "pitch": round(voice["pitch"] - print_["pitch"], 3)}


def compare(voice, print_):
    """('match' | 'different', score). A score above 1 is beyond the owner's own range."""
    m = measure(voice, print_)
    pitch = abs(m["pitch"]) / max(PITCH_LIMIT, 4 * print_["spread"])
    tract = abs(m["shift"]) / print_["shift_limit"]
    score = max(pitch, tract)
    return ("different" if score > 1 else "match"), round(score, 3)


def load():
    try:
        data = json.loads(PATH.read_text(encoding="utf-8"))
        if data.get("version") == 2 and len(data.get("envelope", ())) == GRID:
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return None


def save(data):
    PATH.parent.mkdir(exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(PATH)


def forget():
    """Delete the stored voice print. True if one existed."""
    try:
        PATH.unlink()
        return True
    except FileNotFoundError:
        return False


def check(pcm, print_=None):
    """'off' (nothing enrolled), 'unclear' (too little speech), 'match' or 'different'; plus the score."""
    print_ = print_ or load()
    if not print_:
        return "off", 0.
    voice = features(pcm)
    if voice is None:
        return "unclear", 0.
    return compare(voice, print_)
