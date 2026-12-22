"""The Hey Jarvis detector fires once per utterance and never on audio heard before a nap.

A fake model stands in for openwakeword. Like the real one (measured 21 Dec 2026), it keeps a buffer
of recent audio, so its score stays high for many frames after the phrase and again when feeding resumes.
"""
import threading

import numpy as np

from core import wake_word

FRAME = 512


class BufferedModel:
    """Scores 0.99 while the phrase is inside its last ~1.3 s of audio, as the real model's buffers do."""
    def __init__(self):
        self.recent = []
        self.resets = 0

    def predict(self, frame):
        self.recent = (self.recent + [bool(frame[0] == 7)])[-40:]
        return {"hey_jarvis_v0.1": .99 if any(self.recent) else .01}

    def reset(self):
        self.recent = []
        self.resets += 1


def detector():
    fired = []
    det = wake_word.WakeWordDetector(on_detect=lambda: fired.append(1), logger=lambda *_: None)
    det._model, det._running, det._ready = BufferedModel(), True, True
    return det, fired


def run(det, frames):
    for f in frames:
        det._process(f)


phrase = [np.full(FRAME, 7, np.int16)] * 6          # "Hey Jarvis": about 0.2 s
quiet = [np.zeros(FRAME, np.int16)] * 45            # 1.4 s of room tone


def test_one_utterance_fires_once():
    det, fired = detector()
    run(det, phrase + quiet)
    assert fired == [1]                             # 20-22 before the fix
    assert det._model.resets == 2                   # at the detection and when the cooldown ends


def test_a_second_request_after_the_cooldown_still_wakes():
    det, fired = detector()
    run(det, phrase + quiet + phrase + quiet)
    assert len(fired) == 2


def test_audio_from_before_a_nap_does_not_wake_it_again():
    det, fired = detector()
    det._model.recent = [True] * 10                 # the model still holds a phrase heard before the nap
    det.reset()                                     # JarvisLive.sleep() calls this
    run(det, quiet)                                 # nobody speaks afterwards
    assert fired == [] and det._model.resets == 1


def test_stop_is_never_lost_and_the_thread_ends():
    det, fired = detector()
    det._queue.put_nowait(phrase[0])
    det._queue.put_nowait(None)                     # stop() queued while a detection drains the queue
    det._drain()
    assert det._queue.get_nowait() is None
    worker = threading.Thread(target=det._loop, daemon=True)
    for f in phrase:
        det._queue.put_nowait(f)
    det._queue.put_nowait(None)
    worker.start()
    worker.join(5)
    assert not worker.is_alive() and fired == [1]


def test_sleep_resets_the_detector():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from main import JarvisLive
    host = SimpleNamespace(_awake=True, _wake_detector=Mock(), set_speaking=Mock(),
                           ui=SimpleNamespace(set_state=Mock(), write_log=Mock()))
    JarvisLive.sleep(host, reason="test")
    host._wake_detector.reset.assert_called_once()
    assert host._awake is False
