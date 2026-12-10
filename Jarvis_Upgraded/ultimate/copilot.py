"""One-shot, visibly scoped desktop context. No screenshot or background watcher."""
from pathlib import Path
import re
import threading

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox,
                             QPlainTextEdit, QPushButton, QVBoxLayout)
from .panel import STYLE, plain
from .preferences import NEVER_COPILOT, approved_apps

APPROVED_PROCESSES = {"notepad.exe", "code.exe", "code - insiders.exe", "acrord32.exe", "acrobat.exe"}
SENSITIVE = re.compile(r"\b(passwords?|passphrases?|passkeys?|credentials?|secrets?|lock screen|sign.?in|sign.?on|log.?in|"
                       r"log.?on|2fa|mfa|two.(?:factor|step)|one.time (?:code|password)|otp|verification code|"
                       r"authenticator|incognito|inprivate|private (?:browsing|window)|vault)\b", re.I)


def _readable(window):
    """Visible, not minimised, not a sign-in or password screen, never a blocked app."""
    return (window.is_visible and not window.is_minimized and window.process_name.casefold() not in NEVER_COPILOT
            and not SENSITIVE.search(window.title))


def allowed(window, extra=()):
    """The built-in apps plus those the owner approved (extra); the sensitive-screen rules apply to all of them."""
    return _readable(window) and window.process_name.casefold() in APPROVED_PROCESSES | set(extra)


def approved_windows(extra=()):
    from anywhere.desktop import desktop_state
    from core.computer_observer import list_windows
    if desktop_state() != "online":
        return []
    return [w for w in list_windows() if allowed(w, extra)][:20]


def candidate_apps(extra=()):
    """Apps with an open window that could be approved: one entry per process, with a sample window title."""
    from anywhere.desktop import desktop_state
    from core.computer_observer import list_windows
    if desktop_state() != "online":
        return []
    seen = {}
    for w in list_windows():
        name = w.process_name.casefold()
        # only names an approval can actually store (psutil may report "unknown" for a protected process)
        if (_readable(w) and name not in APPROVED_PROCESSES | set(extra) and name not in seen
                and approved_apps((name,)) == (name,)):
            seen[name] = w.title[:60]
    return sorted(seen.items())


def context_for(selected, extra=()):
    from core.computer_observer import inspect_window_controls
    current = next((w for w in approved_windows(extra) if (w.hwnd, w.pid, w.title, w.process_name) ==
                    (selected.hwnd, selected.pid, selected.title, selected.process_name)), None)
    if current is None:
        return ""
    try:
        controls = inspect_window_controls(current, max_elements=35, public_labels_only=True)
    except Exception:
        return ""
    labels = [f"{x['control_type']}: {x['text'][:120]}" for x in controls if x.get('text') and not SENSITIVE.search(x['text'])]
    return f"Application: {current.process_name}\nWindow: {current.title[:200]}\n" + (
        "\n".join(dict.fromkeys(labels)) if labels else "No accessible control labels found. Paste selected text if you want to include it.")


class Copilot(QDialog):
    observed = pyqtSignal(int, str)
    answered = pyqtSignal()

    def __init__(self, parent, explain, apps=lambda: (), approve=None, forget=None):
        super().__init__(parent)
        self.explain = explain
        self.apps, self.approve, self.forget = apps, approve, forget
        self.generation = 0
        self.setWindowTitle("Jarvis Ultimate · Desktop Copilot")
        self.setStyleSheet(STYLE)
        self.resize(630, 455)
        lay = QVBoxLayout(self)
        tip = plain("Choose a supported app and read its window labels once. Review or edit the preview. Only Explain sends it to your configured AI model.")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        row = QHBoxLayout()
        self.window_box = QComboBox()
        row.addWidget(self.window_box, 1)
        for label, fn in (("Refresh windows", self.refresh), ("Read selected window", self.read)):
            button = QPushButton(label)
            button.clicked.connect(fn)
            row.addWidget(button)
        lay.addLayout(row)
        apps_row = QHBoxLayout()
        for label, fn in (("Approve another app…", self.choose_app), ("Forget added apps", self.forget_apps)):
            button = QPushButton(label)
            button.clicked.connect(fn)
            apps_row.addWidget(button)
        lay.addLayout(apps_row)
        file_row = QHBoxLayout()
        for title, count in (("Preview document", 1), ("Compare two documents", 2)):
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, count=count: self.read_files(count))
            file_row.addWidget(button)
        lay.addLayout(file_row)
        self.preview = QPlainTextEdit()
        self.preview.setPlaceholderText("Read a window or paste selected text here.")
        lay.addWidget(self.preview, 1)
        self.question = QLineEdit()
        self.question.setMaxLength(500)
        self.question.setPlaceholderText("Optional question about this preview")
        lay.addWidget(self.question)
        self.send = QPushButton("Explain this preview with AI")
        self.send.clicked.connect(self.ask)
        lay.addWidget(self.send)
        self.status = plain("No observation has been made.")
        lay.addWidget(self.status)
        self.observed.connect(self._on_observed)
        self.answered.connect(lambda: self.send.setEnabled(True))

    def refresh(self):
        self.window_box.clear()
        for win in approved_windows(self.apps()):
            self.window_box.addItem(f"{win.process_name} · {win.title[:80]}", win)
        if not self.window_box.count():
            self.status.setText("No approved app has an open window. Open Notepad, VS Code or Acrobat, or press "
                                "'Approve another app…' to add one, then refresh.")
        else:
            extra = self.apps()
            self.status.setText(f"{self.window_box.count()} window(s) ready. Approved: Notepad, VS Code, Acrobat"
                                + (" and the apps you added: " + ", ".join(extra) + "." if extra else "."))

    def choose_app(self):
        if self.approve is None:
            return
        options = candidate_apps(self.apps())
        if not options:
            self.status.setText("No other app has an open window to approve. Open it, then try again.")
            return
        labels = [f"{name}  ·  {title}" for name, title in options]
        picked, ok = QInputDialog.getItem(self, "Approve an app for Desktop Copilot",
                                          "Desktop Copilot reads only apps you approve. Choose one:", labels, 0, False)
        if not ok:
            return
        name = options[labels.index(picked)][0]
        sure = QMessageBox.question(self, "Approve this app?",
            f"Allow Desktop Copilot to read the visible labels of {name} windows when you press 'Read selected "
            "window'?\n\nIt reads only when you press that button, never in the background. Password, sign-in and "
            "private-browsing screens stay blocked. You can undo this with 'Forget added apps'.")
        if sure == QMessageBox.StandardButton.Yes:
            self.add_app(name)

    def add_app(self, name):
        """Approve one app (after the owner confirmed). Blocked apps are refused here as well."""
        if self.approve is None or name.casefold() in NEVER_COPILOT:
            return False
        self.approve(name.casefold())
        self.refresh()
        return True

    def forget_apps(self):
        if self.forget is not None:
            self.forget()
            self.refresh()

    def read(self):
        selected = self.window_box.currentData()
        if not selected:
            return
        self.generation += 1
        token = self.generation
        self.status.setText("Reading the selected window locally…")
        extra = self.apps()
        threading.Thread(target=lambda: self.observed.emit(token, context_for(selected, extra)), daemon=True, name="ultimate-observe").start()

    def read_files(self, count):
        if getattr(self, "reading_file", False):
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose an approved document to preview", "",
            "Documents (*.pdf *.txt *.docx *.py *.json *.csv *.tsv *.md *.log)")
        if not paths:
            return
        if len(paths) != count:
            self.status.setText(f"Choose exactly {count} document(s).")
            return
        self.generation += 1
        token = self.generation
        self.reading_file = True
        self.status.setText("Reading local excerpts…")

        def run():
            from .documents import excerpt
            try:
                texts = [(Path(p).name, excerpt(p, limit=2600 if count == 2 else 5200)) for p in paths]
                self.observed.emit(token, "\n\n".join(f"Excerpt: {name[:100]}\n{text or '(No extractable text)'}" for name, text in texts))
            except Exception:
                self.observed.emit(token, "No excerpt available. Check file size, permissions, or the optional PDF/Word parser.")
            finally:
                self.reading_file = False
        if count == 2:
            self.question.setText("Compare these two excerpts and identify meaningful differences. Say what cannot be determined from the excerpts.")
        threading.Thread(target=run, daemon=True, name="ultimate-document").start()

    def _on_observed(self, token, text):
        if token != self.generation:
            return
        self.preview.setPlainText(text)
        self.status.setText("Review the preview before sending." if text else "The window is unavailable or has changed. Refresh and try again.")

    def ask(self):
        value = self.preview.toPlainText().strip()
        if not value or len(value) > 6000:
            self.status.setText("Use a preview of 1–6,000 characters.")
            return
        self.send.setEnabled(False)
        self.status.setText("Sent to the assistant. The answer opens separately.")
        question = self.question.text().strip() or "Explain the context, and explain any visible errors or controls."

        def run():
            try:
                self.explain(question, value)
            finally:
                self.answered.emit()
        threading.Thread(target=run, daemon=True, name="ultimate-explain").start()

    def hideEvent(self, event):
        self.generation += 1
        self.preview.clear()
        self.question.clear()
        super().hideEvent(event)
