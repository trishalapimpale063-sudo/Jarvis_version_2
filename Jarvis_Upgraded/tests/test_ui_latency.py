"""The JARVIS window stays responsive while the activity log is busy and the owner types (tools/ui_latency_check.py)."""
import json

import pytest
from PyQt6.QtWidgets import QApplication

from memory import config_manager as config
from tools import ui_latency_check as lat
from ultimate import preferences


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    import ui
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(preferences, "PATH", tmp_path / "appearance.json")
    win = ui.MainWindow("face.png")
    win.resize(1280, 800)
    win.show()
    for _ in range(20):
        app.processEvents()
    try:
        yield win, app
    finally:
        win.close()
        app.processEvents()


def test_typing_while_the_log_is_busy(desktop):
    win, app = desktop
    results = {"idle": lat.measure(win, app, 2.0),
               "log_stream": lat.measure(win, app, 3.0, log_every_ms=60),
               "typing_with_log": lat.measure(win, app, 3.0, log_every_ms=60, type_text="open notepad and type hello " * 2)}
    print("\nUI_LATENCY " + json.dumps(results))
    assert lat._chat_box(win) is not None
    # After the log fix: the window never stalls long enough to drop a keystroke while the log streams.
    assert results["typing_with_log"]["heartbeat_max_ms"] < 250
    assert len(win._log._queue) < 5                                  # lines do not pile up behind an animation


def _old_render(self):
    """The previous ChatMessageWidget._render_body (rebuilt every block), kept here only to measure against."""
    import ui
    for w in self._body_widgets:
        self._body_lay.removeWidget(w)
        w.setParent(None)
        w.deleteLater()
    self._body_widgets = []
    for ctype, lang, val in ui.parse_markdown_chunks(self._content):
        w = ui.CodeBlockWidget(lang, val, self) if ctype == "code" else self._make_text_block(val)
        self._body_lay.addWidget(w)
        self._body_widgets.append(w)


def _stream(widget, app, text, step=60):
    import time
    started = time.perf_counter()
    for i in range(step, len(text), step):
        widget.set_content(text[:i])
        app.processEvents()
    widget.set_content(text)
    app.processEvents()
    return (time.perf_counter() - started) * 1000


def test_a_streaming_reply_updates_in_place_and_is_faster(desktop, monkeypatch):
    import ui
    win, app = desktop
    text = ("Here is part of a long answer, with **bold** words and a list:\n\n- one item\n- two items\n\n") * 14 \
        + "```python\nprint('hello')\n```\n\nAnd a final paragraph after the code."
    new = ui.ChatMessageWidget("assistant", "…", "00:00:00", "Jarvis", None)
    new.set_content(text[:200])
    first = new._body_widgets[0]
    new_ms = _stream(new, app, text)
    assert new._body_widgets[0] is first                              # the first block was never rebuilt
    reference = ui.ChatMessageWidget("assistant", text, "00:00:00", "Jarvis", None)
    shown = lambda w: [b.toPlainText() if hasattr(b, "toPlainText") else type(b).__name__ for b in w._body_widgets]  # noqa: E731
    assert shown(new) == shown(reference)                             # same result as building it once
    monkeypatch.setattr(ui.ChatMessageWidget, "_render_body", _old_render)
    old = ui.ChatMessageWidget("assistant", "…", "00:00:00", "Jarvis", None)
    old_ms = _stream(old, app, text)
    print(f"\nSTREAM_RENDER old {old_ms:.0f} ms, new {new_ms:.0f} ms for {len(text)} characters")
    assert new_ms < old_ms
