"""Qt forms for the local notebook and the Your World dashboard."""
from datetime import date
from sqlite3 import Error as DatabaseError

from PyQt6.QtCore import QDateTime, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDateTimeEdit, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
                             QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)
from .notebook import KINDS, Notebook
from .panel import STYLE, plain


class Notes(QDialog):
    changed = pyqtSignal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Jarvis Ultimate · Notes & reminders")
        self.setStyleSheet(STYLE)
        self.resize(740, 540)
        self.db = Notebook()
        self.current = None
        lay = QVBoxLayout(self)
        lay.addWidget(plain("Stored on this laptop. Reminder alerts appear while Jarvis is running."))
        self.search = QLineEdit()
        self.search.setMaxLength(100)
        self.search.setPlaceholderText("Search titles, notes or categories")
        lay.addWidget(self.search)
        self._search_timer = QTimer(self, interval=180, singleShot=True)
        self.search.textChanged.connect(lambda _: self._search_timer.start())
        self._search_timer.timeout.connect(self.refresh)
        split = QHBoxLayout()
        lay.addLayout(split, 1)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._selected)
        split.addWidget(self.list, 1)
        fields = QFormLayout()
        split.addLayout(fields, 2)
        self.kind = QComboBox()
        self.kind.addItems(KINDS)
        fields.addRow("Kind", self.kind)
        self.title = QLineEdit()
        self.title.setMaxLength(100)
        fields.addRow("Title", self.title)
        self.category = QLineEdit()
        self.category.setMaxLength(50)
        fields.addRow("Category", self.category)
        self.body = QPlainTextEdit()
        fields.addRow("Details", self.body)
        self.due_at = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.due_at.setCalendarPopup(True)
        self.kind.currentTextChanged.connect(lambda text: self.due_at.setEnabled(text == "Reminder"))
        fields.addRow("Reminder time", self.due_at)
        self.done = QCheckBox("Completed")
        fields.addRow(self.done)
        row = QHBoxLayout()
        for label, action in (("New", self.new), ("Save", self.save), ("Delete", self.delete)):
            button = QPushButton(label)
            button.clicked.connect(action)
            row.addWidget(button)
        lay.addLayout(row)
        self.status = plain()
        lay.addWidget(self.status)
        self.new()

    def refresh(self, selected=None):
        selected = selected or (self.current and self.current['id'])
        try:
            rows = self.db.items(self.search.text(), selected=selected)
        except (OSError, DatabaseError):
            self.status.setText("Notebook unavailable. The file has been left untouched.")
            return
        self.list.clear()
        for entry in rows:
            item = QListWidgetItem(('✓  ' if entry['done'] else '') + entry['title'])
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.list.addItem(item)
            if entry['id'] == selected:
                self.list.setCurrentItem(item)

    def _selected(self, current, _previous):
        if current is None:
            return
        self.current = row = current.data(Qt.ItemDataRole.UserRole)
        self.kind.setCurrentText(row['kind'])
        self.title.setText(row['title'])
        self.category.setText(row['category'])
        self.body.setPlainText(row['body'])
        self.done.setChecked(bool(row['done']))
        self.due_at.setDateTime(QDateTime.fromSecsSinceEpoch(int(row['due'])) if row['due'] else QDateTime.currentDateTime().addSecs(3600))

    def new(self):
        self.list.setCurrentRow(-1)
        self.current = None
        self.kind.setCurrentIndex(0)
        self.title.clear()
        self.category.clear()
        self.body.clear()
        self.done.setChecked(False)
        self.due_at.setDateTime(QDateTime.currentDateTime().addSecs(3600))
        self.due_at.setEnabled(False)
        self.title.setFocus()

    def save(self):
        try:
            row = self.current or {}
            id = self.db.save(id=row.get('id'), revision=row.get('revision'), kind=self.kind.currentText(), title=self.title.text(),
                              body=self.body.toPlainText(), category=self.category.text(), done=self.done.isChecked(),
                              due=self.due_at.dateTime().toSecsSinceEpoch())
            self.search.clear()
            self.refresh(id)
            self.changed.emit()
            self.status.setText("Saved locally.")
        except ValueError as exc:
            self.status.setText(str(exc))
        except (OSError, DatabaseError):
            self.status.setText("Could not save this item.")

    def delete(self):
        if self.current is None or QMessageBox.question(self, "Delete item?", "Delete the selected item from this laptop?") != QMessageBox.StandardButton.Yes:
            return
        try:
            self.db.delete(self.current['id'], self.current['revision'])
            self.new()
            self.refresh()
            self.changed.emit()
            self.status.setText("Deleted.")
        except (ValueError, OSError, DatabaseError):
            self.status.setText("Could not delete this item. Refresh and try again.")


class World(QDialog):
    """Your World: a local dashboard (9 Dec 2026). Today's to-dos and reminders, upcoming Windows reminders, JARVIS and
    specialist status, and this PC. The weather check is the only part that uses the network, and only on request."""
    loaded = pyqtSignal(int, dict)
    weather_ready = pyqtSignal(int, str)

    def __init__(self, parent, status=lambda: ("", False), city=lambda: "", enabled=lambda: True, activate=None):
        super().__init__(parent)
        self.setWindowTitle("Jarvis Ultimate · Your World")
        self.resize(620, 495)
        self.setStyleSheet(STYLE)
        self.status, self.city, self.enabled = status, city, enabled
        self.layout = QVBoxLayout(self)
        self.heading = plain()
        self.heading.setStyleSheet("font-size:17px; font-weight:600; padding:4px 0;")
        self.layout.addWidget(self.heading)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("agenda")
        content.setStyleSheet("QWidget#agenda {background:#0b1620;}")
        body = QVBoxLayout(content)
        scroll.setWidget(content)
        self.layout.addWidget(scroll)
        self.activate_pick = activate
        self.picks = []
        self.pick_rows = []
        self.work = plain()
        self.work.setWordWrap(True)
        self.work.setStyleSheet("color:#c1dbef; background:#102232; padding:8px; border-radius:6px;")
        self.work.hide()
        body.addWidget(self.work)
        self.work_timer = QTimer(self, interval=500)
        self.work_timer.timeout.connect(self._progress)
        self.focus = plain()
        self.focus.setWordWrap(True)
        self.focus.setStyleSheet("color:#71e0ed; font-size:14px; font-weight:600;")
        body.addWidget(self.focus)
        for index in range(3):
            card = QWidget()
            card.setObjectName("priority")
            card.setStyleSheet("QWidget#priority {background:#132738; border-radius:8px;}"
                               "QLabel {background:transparent;}")
            row = QHBoxLayout(card)
            labels = QVBoxLayout()
            labels.setSpacing(2)
            reason = plain()
            reason.setObjectName("reason")
            reason.setStyleSheet("color:#82cbd8; font-size:11px;")
            labels.addWidget(reason)
            title = plain()
            title.setStyleSheet("font-size:14px; font-weight:600;")
            title.setWordWrap(True)
            labels.addWidget(title)
            row.addLayout(labels, 1)
            button = QPushButton()
            button.setMinimumWidth(98)
            button.clicked.connect(lambda _, i=index: self._pick(i))
            row.addWidget(button)
            body.addWidget(card)
            card.hide()
            self.pick_rows.append((card, title, button))
        self.section = {}
        for key in ("today", "scheduled", "jarvis", "specialists", "pc", "weather"):
            row = plain()
            row.setWordWrap(True)
            row.setTextFormat(Qt.TextFormat.PlainText)
            self.section[key] = row
            body.addWidget(row)
        self.rows = [self.section["today"]]                     # older callers read the first row
        body.addStretch(1)
        buttons = QHBoxLayout()
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(lambda: self.refresh(self.enabled()))     # the off switch still applies
        self.weather_button = QPushButton("Check weather")
        self.weather_button.clicked.connect(self.check_weather)
        for b in (self.refresh_button, self.weather_button):
            buttons.addWidget(b)
        buttons.addStretch(1)
        self.layout.addLayout(buttons)
        self.generation = 0             # a newer refresh, or switching off, discards older background results
        self.weather_token, self.weather_city = 0, ""
        self.loaded.connect(self._on_loaded)
        self.weather_ready.connect(self._on_weather)

    def hideEvent(self, event):
        self.work_timer.stop()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self.enabled():
            self.work_timer.start()

    def _progress(self):
        from core.presentation import task_snapshot, current_task_progress
        task, _ = task_snapshot()
        visible = bool(self.enabled() and task and task.status in {"RUNNING", "WAITING_CONFIRMATION", "STOP_REQUESTED"})
        self.work.setVisible(visible)
        self.work.setText(current_task_progress() if visible else "")

    def _pick(self, index):
        if self.enabled() and self.activate_pick and index < len(self.picks):
            try:
                message = self.activate_pick(self.picks[index])
            except (OSError, DatabaseError):
                message = "Could not check that item. Refresh and try again."
            if message:
                self.focus.setText(message)
            else:
                self.hide()

    def refresh(self, enabled=True):
        today = date.today()
        self.picks = []
        self.focus.clear()
        for card, title, button in self.pick_rows:
            card.hide()
            title.clear()
            button.setToolTip("")
            button.setAccessibleName("")
        if not enabled:
            self.work_timer.stop()
            self.work.clear()
            self.work.hide()
            self.generation += 1
            self.weather_token += 1
            self.heading.setText("Your World is switched off in Experience settings.")
            for row in self.section.values():
                row.setText("")
            self.weather_button.setEnabled(False)
            return
        self.heading.setText(today.strftime("%A, %d %B %Y"))
        self._progress()
        if self.isVisible():
            self.work_timer.start()
        self.focus.setText("Finding your next steps…")
        self.section["today"].setText("")
        connection, muted = self.status()
        from .world import jarvis_status
        self.section["jarvis"].setText(jarvis_status(connection, muted))
        city = self.city()
        if city != self.weather_city:
            self.weather_token += 1
            self.section["weather"].setText("")
        self.weather_button.setEnabled(bool(city))
        self.weather_button.setText(f"Check weather in {city}" if city else "Check weather (set a city in settings)")
        for key, text in (("scheduled", "Scheduled: checking…"), ("specialists", "Specialists: checking…"),
                          ("pc", "This PC: checking…")):
            self.section[key].setText(text)
        self.generation += 1
        token = self.generation

        def gather():
            from . import world
            data = {}
            data["picks"], data["unavailable"] = world.picks()
            shown = {p.target for p in data["picks"] if p.action == "Review"}
            try:
                data["today"] = Notebook().briefing(shown) if shown else Notebook().briefing()
                if not data["today"] and not data["picks"]:
                    data["today"] = ["No open to-dos or reminders yet."]
            except (OSError, DatabaseError, ValueError, OverflowError):
                data["today"] = ["Notebook unavailable."]
            try:
                data["scheduled"] = [(w.strftime("%a %d %b %H:%M"), m) for w, m in world.scheduled()]
            except Exception:
                data["scheduled"] = None
            try:
                data["specialists"] = world.specialists_verified() or "missing"
            except Exception:
                data["specialists"] = "error"
            data["pc"] = world.pc_status()
            self.loaded.emit(token, data)
        import threading
        threading.Thread(target=gather, daemon=True, name="ultimate-world").start()

    def _on_loaded(self, token, data):
        if token != self.generation or not self.enabled():
            return
        self.picks = data.get("picks", [])
        hint = "Up next" if self.picks else "No suggestions yet. Add a to-do in Notes & reminders."
        if data.get("unavailable"):
            hint = "Could not check " + ", ".join(data["unavailable"]) + "."
        self.focus.setText(hint)
        for pick, (card, title, button) in zip(self.picks, self.pick_rows):
            text = " ".join(pick.title.split())
            card.findChild(type(title), "reason").setText(pick.reason)
            title.setText(text if len(text) <= 88 else text[:85] + "…")
            button.setText(pick.action)
            button.setAccessibleName(pick.action + " " + text)
            button.setToolTip(text)
            button.setEnabled(self.activate_pick is not None)
            card.show()
        other = data.get("today", [])
        self.section["today"].setText("Today:\n  " + "\n  ".join(other[:5]))
        self.section["today"].setVisible(bool(other))
        rows = data.get("scheduled")
        if rows is None:
            self.section["scheduled"].setText("Scheduled: reminders folder unavailable.")
        else:
            self.section["scheduled"].setText("Scheduled: " + ("; ".join(f"{w}: {m}" for w, m in rows) if rows
                                                              else "no upcoming Windows reminders."))
        counts = data.get("specialists")
        self.section["specialists"].setText(
            "Specialists: the Agents folder was not found next to JARVIS." if counts == "missing" else
            "Specialists: could not be checked." if not isinstance(counts, tuple) else
            f"Specialists: {counts[0]} of {counts[1]} verified against their reviewed files.")
        self.section["pc"].setText("This PC: " + data.get("pc", "not available"))

    def check_weather(self):
        city = self.city()
        if not city or not self.enabled() or not self.weather_button.isEnabled():
            return
        self.weather_token += 1
        token, self.weather_city = self.weather_token, city
        self.weather_button.setEnabled(False)          # one check at a time
        self.section["weather"].setText(f"Weather: checking {city}…")
        from .world import weather
        import threading
        threading.Thread(target=lambda: self.weather_ready.emit(token, weather(city)), daemon=True,
                         name="ultimate-weather").start()

    def _on_weather(self, token, text):
        if token != self.weather_token:
            return                                     # switched off, or the city changed, meanwhile
        self.section["weather"].setText("Weather: " + text)
        self.weather_button.setEnabled(bool(self.city()) and self.enabled())
