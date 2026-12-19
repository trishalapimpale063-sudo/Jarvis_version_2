"""Ultimate · LLM Council window (ADR-013): choose the members, see the cost, ask, and read the answers and reviews."""
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QListWidget, QListWidgetItem, QPlainTextEdit,
                             QPushButton, QTextBrowser, QVBoxLayout)

from .panel import STYLE, plain


class SafeBrowser(QTextBrowser):
    """Shows model text and nothing it points at: no images, files or network paths are ever loaded."""

    def loadResource(self, kind, url):
        return None


class CouncilWindow(QDialog):
    listed = pyqtSignal(int, list)
    progressed = pyqtSignal(int, str)
    finished = pyqtSignal(int, object, str)                  # run token, Result or None, error text

    def __init__(self, parent=None, engine=None):
        super().__init__(parent)
        if engine is None:
            from core import council as engine
        self.engine = engine
        self.setWindowTitle("Jarvis Ultimate · LLM Council")
        self.resize(820, 700)
        self.setStyleSheet(STYLE)
        lay = QVBoxLayout(self)
        intro = plain("Several AI models answer on their own, then review each other's answers without seeing who "
                      "wrote them, and a chairman writes one answer. Only your question is sent: no memory, files or "
                      "chat history.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.question = QPlainTextEdit()
        self.question.setPlaceholderText("Ask a question worth several opinions, e.g. 'Should I rent or buy a flat "
                                         "in my situation: …'")
        self.question.setMaximumHeight(110)
        lay.addWidget(self.question)
        lay.addWidget(plain("Members"))
        self.members = QListWidget()
        self.members.setMaximumHeight(112)
        lay.addWidget(self.members)
        self.quick = QCheckBox("Quick council: skip the debate and peer review (fewer model calls)")
        lay.addWidget(self.quick)
        self.debate = QCheckBox("Debate round: members criticise each other's answers and improve their own")
        self.debate.setChecked(True)
        lay.addWidget(self.debate)
        self.cost = plain()
        self.cost.setWordWrap(True)
        lay.addWidget(self.cost)
        row = QHBoxLayout()
        self.ask_button = QPushButton("Ask the council")
        self.ask_button.clicked.connect(self.ask)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.setEnabled(False)
        row.addWidget(self.ask_button)
        row.addWidget(self.stop_button)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = plain()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.answer = SafeBrowser()
        self.answer.setOpenExternalLinks(False)
        self.answer.setOpenLinks(False)                      # model text is shown, never followed
        lay.addWidget(self.answer, 1)
        self.details = QCheckBox("Show each member's own answer and review")
        self.details.toggled.connect(self.render)
        lay.addWidget(self.details)
        self.token = 0                                       # a newer run makes an older run's result stale
        self.list_token = 0
        self.cancel = None
        self.result = None
        self._members = []
        self.listed.connect(self._on_listed)
        self.progressed.connect(self._on_progress)
        self.finished.connect(self._on_finished)
        self.members.itemChanged.connect(lambda _item: self.update_cost())
        self.quick.toggled.connect(lambda _on: self.update_cost())
        self.quick.toggled.connect(lambda on: self.debate.setEnabled(not on))
        self.debate.toggled.connect(lambda _on: self.update_cost())
        self.update_cost()

    def running(self):
        return self.cancel is not None

    def debating(self):
        return self.debate.isChecked() and not self.quick.isChecked()

    def refresh(self):
        """List who can sit on the council. Looking for Ollama models can take a couple of seconds, so off the UI thread."""
        if self.running():
            return
        self.list_token += 1
        token = self.list_token
        self.status.setText("Looking for available models…")

        def find():
            try:
                found = self.engine.available_members()
            except Exception:
                found = []
            self.listed.emit(token, found)
        threading.Thread(target=find, daemon=True, name="ultimate-council-members").start()

    def _on_listed(self, token, members):
        if token != self.list_token or self.running():
            return
        self._members = list(members)
        self.members.blockSignals(True)
        self.members.clear()
        for member in self._members:
            item = QListWidgetItem(member.title + ("  (on this PC)" if member.local else ""))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.members.addItem(item)
        self.members.blockSignals(False)
        from core import egress
        if not self._members:
            self.status.setText("Local-only mode is on and no Ollama model is installed, so the council has no members."
                                if egress.blocks_cloud() else
                                "No AI model is available: add a key in Settings → API KEYS, or install an Ollama model.")
        else:
            self.status.setText("Local-only mode: only models on this PC take part." if egress.blocks_cloud() else "")
        self.update_cost()

    def chosen(self):
        return [m for i, m in enumerate(self._members)
                if self.members.item(i) is not None and self.members.item(i).checkState() == Qt.CheckState.Checked]

    def update_cost(self):
        members = self.chosen()
        if not members:
            self.cost.setText("Choose at least one member.")
        else:
            calls = self.engine.calls_needed(len(members), self.quick.isChecked(), self.debating())
            cloud = [m.title for m in members if not m.local]
            where = ("Sends your question to " + ", ".join(cloud) + "." if cloud else
                     "Runs on this PC only; nothing leaves it.")
            self.cost.setText(f"{where} At least {calls} model call(s); it usually takes two to five minutes."
                              + (" With one member you get that model's single answer, with no review: add a key "
                                 "or an Ollama model for a real council." if len(members) == 1 else ""))
        self.ask_button.setEnabled(bool(members) and not self.running())

    def ask(self):
        question = self.question.toPlainText().strip()
        members = self.chosen()
        if not question:
            self.status.setText("Type a question first.")
            return
        if not members or self.running():
            return
        self.token += 1
        token, cancel, quick, debate = self.token, threading.Event(), self.quick.isChecked(), self.debating()
        self.cancel = cancel
        self.result = None                                   # the last answer must not sit under a new question
        self.answer.clear()
        self.ask_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.members.setEnabled(False)
        self.status.setText("Starting the council…")

        def work():
            try:
                result = self.engine.run(question, members, quick=quick, cancel=cancel, debate=debate,
                                         progress=lambda text: self.progressed.emit(token, text))
                self.finished.emit(token, result, "")
            except self.engine.CouncilError as exc:
                self.finished.emit(token, None, str(exc))
            except Exception as exc:
                self.finished.emit(token, None, f"The council failed: {type(exc).__name__}.")
        threading.Thread(target=work, daemon=True, name="ultimate-council").start()

    def stop(self):
        """Ends the run at once: the window is free again and nothing from the stopped run will be shown."""
        if self.cancel is None:
            return
        self.cancel.set()
        self.cancel = None
        self.token += 1                                      # whatever the stopped run still sends is now stale
        self.stop_button.setEnabled(False)
        self.members.setEnabled(True)
        self.update_cost()
        self.status.setText("Stopped. Nothing from that run will be shown; calls already sent may still be billed.")

    def _on_progress(self, token, text):
        if token == self.token and self.running():
            self.status.setText(text)

    def _on_finished(self, token, result, error):
        if token != self.token:
            return
        self.cancel = None
        self.stop_button.setEnabled(False)
        self.members.setEnabled(True)
        self.update_cost()
        if error:
            self.status.setText(error)
            return
        self.result = result
        self.status.setText(f"Done · {result.calls} model call(s).")
        self.render()

    def render(self, *_):
        if self.result is None:
            return
        text = self.engine.format_text(self.result)
        if self.details.isChecked():
            text += "\n\n---\n\n" + self.engine.format_details(self.result)
        self.answer.setMarkdown(text)
