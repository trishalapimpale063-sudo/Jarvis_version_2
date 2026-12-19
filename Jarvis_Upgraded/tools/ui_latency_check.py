"""tools/ui_latency_check.py — how long the JARVIS window's UI thread stalls, measured, not guessed.

A 10 ms heartbeat timer runs while the real main window shows (1) nothing happening, (2) a stream of activity-log lines
like a running task produces, and (3) the same while typing into the chat box. Any gap between heartbeats is time
the window could not react to a keystroke. Run it through the isolated test runner so no real settings are touched:

    python tools/run_tests.py tests/test_ui_latency.py -q -s
"""
from __future__ import annotations

import statistics
import time


def measure(win, app, seconds: float, *, log_every_ms: int = 0, type_text: str = "") -> dict:
    from PyQt6.QtCore import QTimer, Qt
    from PyQt6.QtTest import QTest
    gaps, last = [], [time.perf_counter()]

    def beat():
        now = time.perf_counter()
        gaps.append((now - last[0]) * 1000)
        last[0] = now
    hb = QTimer()
    hb.setTimerType(Qt.TimerType.PreciseTimer)
    hb.timeout.connect(beat)
    hb.start(10)
    feeder = None
    if log_every_ms:
        n = [0]

        def feed():
            n[0] += 1
            win._log.append_log(f"SYS: Freefall · click \"Button {n[0]}\" in the window that is in front of you now")
        feeder = QTimer()
        feeder.timeout.connect(feed)
        feeder.start(log_every_ms)
    box = _chat_box(win)
    key_ms = []
    end = time.perf_counter() + seconds
    i = 0
    while time.perf_counter() < end:
        if type_text and box is not None and i < len(type_text):
            t = time.perf_counter()
            QTest.keyClick(box, type_text[i])
            key_ms.append((time.perf_counter() - t) * 1000)
            i += 1
        app.processEvents()
        time.sleep(0.03 if type_text else 0.005)
    hb.stop()
    if feeder:
        feeder.stop()
    gaps = gaps[1:] or [0.0]
    over = [g for g in gaps if g > 50]
    out = {"heartbeat_p95_ms": round(sorted(gaps)[int(len(gaps) * .95) - 1], 1), "heartbeat_max_ms": round(max(gaps), 1),
           "stalls_over_50ms": len(over), "beats": len(gaps)}
    if key_ms:
        out.update(keys=len(key_ms), key_median_ms=round(statistics.median(key_ms), 2), key_max_ms=round(max(key_ms), 1))
    return out


def _chat_box(win):
    from PyQt6.QtWidgets import QLineEdit, QPlainTextEdit, QTextEdit
    orb = getattr(getattr(win, "_ultimate", None), "orb", None)
    edit = getattr(getattr(orb, "composer", None), "edit", None)
    if edit is not None and edit.isVisible():
        return edit
    for w in win.findChildren((QLineEdit, QPlainTextEdit, QTextEdit)):
        if w.isVisible() and not w.isReadOnly():
            return w
    return None
