"""Voice print: enrolment, match / mismatch, storage, and the command bar's use of it.

The voices are synthetic: a pitch pulse train shaped by vowel resonances, scaled for vocal-tract length.
These tests prove the mechanics and the safety direction (a mismatch only asks for Enter); they say
nothing about accuracy on real people. That was measured separately with Windows voices (simulated).
"""
import json
from unittest.mock import patch

import numpy as np
import pytest

from core import voice_print

VOWELS = ((730, 1090, 2440), (270, 2290, 3010), (300, 870, 2240), (530, 1840, 2480), (570, 840, 2410))


def speak(f0, tract=1.0, seed=0, seconds=1.6):
    """Syllables of pulse-train 'speech'. tract > 1 means a shorter vocal tract (higher resonances)."""
    rng = np.random.default_rng(seed)
    out = [np.zeros(1600)]
    freqs = np.fft.rfftfreq(3200, 1 / 16000)
    for i in range(int(seconds / .24)):
        n = 3200
        pitch = f0 * (1 + .06 * np.sin(np.linspace(0, 3, n) + seed) + .01 * rng.standard_normal())
        phase = np.cumsum(pitch / 16000)
        pulses = (np.diff(np.floor(phase), prepend=0) > 0).astype(float)
        shape = sum(1 / (1 + ((freqs - f * tract) / (60 + .06 * f)) ** 2) for f in VOWELS[(i + seed) % 5]) + .02
        syllable = np.fft.irfft(np.fft.rfft(pulses) * shape, n) * np.hanning(n)
        out += [syllable, np.zeros(640)]
    x = np.concatenate(out)
    x = x / np.abs(x).max() * 9000 + rng.standard_normal(len(x)) * 40
    return x.astype("<i2").tobytes()


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(voice_print, "PATH", tmp_path / "voice_print.json")
    return tmp_path / "voice_print.json"


def enrol(f0, tract=1.0):
    return voice_print.build([voice_print.features(speak(f0, tract, seed)) for seed in range(4)])


def test_silence_and_short_takes_give_no_verdict(store):
    assert voice_print.features(b"") is None
    assert voice_print.features(np.zeros(16000, "<i2").tobytes()) is None
    assert voice_print.features(speak(120, seconds=.25)[:6000]) is None
    assert voice_print.check(speak(120)) == ("off", 0.)          # nothing enrolled: no effect at all
    voice_print.save(enrol(120))
    assert voice_print.check(np.zeros(16000, "<i2").tobytes())[0] == "unclear"


def test_owner_matches_and_clearly_different_voices_do_not(store):
    owner = enrol(120)
    for seed in range(10, 16):
        assert voice_print.check(speak(120, 1.0, seed), owner)[0] == "match"
    assert voice_print.check(speak(210, 1.15, 20), owner)[0] == "different"      # higher pitch and shorter tract
    assert voice_print.check(speak(124, 1.2, 21), owner)[0] == "different"       # same pitch, shorter tract
    assert voice_print.check(speak(185, 1.0, 22), owner)[0] == "different"       # same tract, 7 semitones higher


def test_stored_print_holds_numbers_only_and_can_be_forgotten(store):
    data = enrol(120)
    voice_print.save(data)
    saved = json.loads(store.read_text(encoding="utf-8"))
    assert set(saved) == {"version", "created", "samples", "envelope", "pitch", "spread", "shift_limit"}
    assert len(saved["envelope"]) == voice_print.GRID and store.stat().st_size < 4000
    assert voice_print.load() == saved
    assert voice_print.forget() and not store.exists() and not voice_print.forget()
    store.write_text('{"version": 1, "mean": [1, 2]}', encoding="utf-8")       # older or damaged file
    assert voice_print.load() is None and voice_print.check(speak(120))[0] == "off"
    with pytest.raises(ValueError):
        voice_print.build([None, voice_print.features(speak(120)), None])


def _bar():
    from tests.test_command_bar import make
    return make()


def _record(desk, pcm):
    assert desk.begin()
    cap = desk.host.command_audio
    cap.feed("stream", np.frombuffer(pcm, "<i2"), cap.key)
    cap.start -= len(pcm) / 32000                    # the take lasted as long as its audio, not 0 ms
    desk.finish()


def test_enrolment_runs_through_the_bar_capture_and_never_runs_a_command(store):
    app, d = _bar()
    try:
        d.submit("k1", "enrol my voice")
        assert d.enrolling == [] and "1 of 4" in d.bar.info.text()
        _record(d, np.zeros(16000, "<i2").tobytes())                            # silence: asked again
        assert d.enrolling == [] and "1 of 4" in d.bar.info.text()
        for seed in range(4):
            _record(d, speak(120, 1.0, seed))
        assert d.enrolling is None and "Voice enrolled" in d.bar.info.text()
        assert voice_print.load()["samples"] == 4
        d.pool.shutdown(wait=True)
        app.processEvents()
        d.host._brain.handle.assert_not_called()
        d.submit("k2", "forget my voice")
        assert not store.exists() and "deleted" in d.bar.info.text()
    finally:
        d.shutdown()
        d.bar.close()


def test_escape_stops_enrolment_without_saving(store):
    app, d = _bar()
    try:
        d.start_enrolment()
        _record(d, speak(120, 1.0, 0))
        d.dismiss()
        assert d.enrolling is None and not store.exists()
    finally:
        d.shutdown()
        d.bar.close()


def test_a_different_voice_waits_for_enter_but_stop_phrases_still_work(store):
    voice_print.save(enrol(120))
    app, d = _bar()
    try:
        cap = d.host.command_audio
        def say(text, pcm):
            key = cap.begin()
            d.latest = key
            with patch("core.offline_speech.command", return_value=(text, 92)), \
                 patch("core.provider_policy.audio", return_value=None):
                d.decode(key, pcm, False)
            return key
        say("open calculator", speak(210, 1.15, 30))                            # someone else
        assert "enrolled voice" in d.bar.info.text() and d.bar.edit.text() == "open calculator"
        app.processEvents()
        d.host._brain.handle.assert_not_called()
        cap.cancel()
        say("open calculator", speak(120, 1.0, 31))                             # the owner
        cap.cancel()
        say("stop speaking", speak(210, 1.15, 32))                              # anyone may stop it
        d.pool.shutdown(wait=True)
        app.processEvents()
        calls = sorted(c.args[0] for c in d.host._brain.handle.call_args_list)  # pool threads: any order
        assert calls == ["open calculator", "stop speaking"]
        d.enter()                                                               # nothing left to confirm twice
        assert d.host._brain.handle.call_count == 2
    finally:
        d.shutdown()
        d.bar.close()
