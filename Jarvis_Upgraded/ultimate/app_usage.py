"""Review and manage local app preferences from the sidebar."""
import sqlite3
from time import monotonic
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QVBoxLayout)
from core import app_memory as usage

_STYLE = """
QDialog {background:#111216;color:#f5f5fa;}
QLabel, QCheckBox {color:#e8eaf0;background:transparent;font:14px 'Segoe UI';}
QLabel#heading {font:600 23px 'Segoe UI';}
QLabel#hint {color:#aeb3c1;font:13px 'Segoe UI';}
QListWidget {border:1px solid #333845;background:#191b22;color:#f0f2fc;border-radius:12px;
             font:14px 'Segoe UI';padding:5px;outline:none;}
QListWidget::item {padding:10px;border-radius:7px;}
QListWidget::item:selected {background:#203c6b;}
QPushButton {border:1px solid #3a3c46;background:#242731;color:#f4f5fa;padding:7px 13px;
             border-radius:8px;font:13px 'Segoe UI';}
QPushButton:disabled {color:#898c95;}
QPushButton:hover {border-color:#7398ed;}
QPushButton#done {background:#245be0;border-color:#245be0;}
QCheckBox::indicator {width:17px;height:17px;border-radius:5px;border:1px solid #596072;background:#20242d;}
QCheckBox::indicator:checked {background:#5185ff;border:3px solid #26457e;width:13px;height:13px;}
"""


class UsageDialog(QDialog):
    def __init__(self, parent, changed):
        super().__init__(parent)
        self.changed = changed
        self.setWindowTitle("App memory")
        self.setStyleSheet(_STYLE)
        self.resize(520, 470)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        def label(text, style="hint"):
            value = QLabel(text)
            value.setWordWrap(True)
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setObjectName(style)
            layout.addWidget(value)
            return value

        label("App memory", "heading")
        self.learn = QCheckBox("Learn which apps I use on this laptop")
        self.learn.setChecked(usage.memory.enabled())
        self.learn.toggled.connect(self.toggle)
        layout.addWidget(self.learn)
        label("While JARVIS runs, it counts active time and switches between supported apps. "
              "Only totals stay on this PC. No screenshots, typing, page addresses or window titles are saved here.")
        self.rows = QListWidget()
        self.rows.setAccessibleName("Apps by active time")
        self.rows.currentRowChanged.connect(self.details)
        layout.addWidget(self.rows, 1)
        self.note = label("")
        self.note.setMinimumHeight(42)
        row = QHBoxLayout()
        self.remove = QPushButton("Forget selected")
        self.remove.clicked.connect(self.forget)
        self.clear = QPushButton("Clear totals")
        self.clear.clicked.connect(lambda: self.forget(all_apps=True))
        done = QPushButton("Done")
        done.setObjectName("done")
        done.clicked.connect(self.accept)
        for button in (self.remove, self.clear, done):
            button.setAutoDefault(False)
        row.addWidget(self.remove)
        row.addWidget(self.clear)
        row.addStretch()
        row.addWidget(done)
        layout.addLayout(row)
        self.reload()

    def toggle(self, on):
        try:
            usage.memory.enable(on)
            self.changed()
            self.details()
        except (OSError, sqlite3.Error):
            self.learn.blockSignals(True)
            self.learn.setChecked(not on)
            self.learn.blockSignals(False)
            self.note.setText("Couldn't save your preference. Check local storage.")

    def reload(self):
        self.rows.clear()
        for app, seconds, visits in usage.memory.top():
            row = QListWidgetItem(f"{usage.APPS[app][0]}    ·    {usage.duration(seconds)}    ·    "
                                  f"{visits} visit{'s' if visits != 1 else ''}")
            row.setData(Qt.ItemDataRole.UserRole, app)
            self.rows.addItem(row)
        self.clear.setEnabled(bool(self.rows.count()))
        if self.rows.count():
            self.rows.setCurrentRow(0)
        else:
            item = QListWidgetItem("No app totals yet")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.rows.addItem(item)
        self.details()

    def details(self):
        item = self.rows.currentItem()
        app = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.remove.setEnabled(bool(app))
        if not self.learn.isChecked():
            self.note.setText("Learning is paused. You can still inspect or clear previous totals.")
            return
        suggested = usage.memory.next_app(app) if app else None
        text = (f"After {usage.APPS[app][0]}, you often use {usage.APPS[suggested][0]}."
                if suggested else "Favorites become available after repeated visits.")
        self.note.setText(text + ' Try “Open my usual browser” or “Open my usual editor”.')

    def forget(self, checked=False, *, all_apps=False):
        app = None if all_apps else self.rows.currentItem().data(Qt.ItemDataRole.UserRole)
        title = "Clear all app totals?" if all_apps else f"Forget {usage.APPS[app][0]}?"
        if QMessageBox.question(self, "App memory", title, QMessageBox.StandardButton.Yes |
                                QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            usage.memory.forget(app)
            self.reload()


class Sampler:
    def __init__(self, panel):
        self.panel = panel
        self.timer = QTimer(panel, interval=10000)
        self.timer.timeout.connect(self.sample)
        self.sync()

    def sync(self):
        self.timer.stop()
        try:
            on = usage.memory.enabled()
        except (OSError, sqlite3.Error):
            on = False
        self.panel.orb.usage.setText("  App memory  ·  " + ("On" if on else "Off"))
        if on:
            self.last = monotonic()
            self.timer.start()

    def sample(self):
        now = monotonic()
        elapsed = round(now - self.last)
        self.last = now
        try:
            usage.memory.observe(usage.foreground(), elapsed)
        except Exception:
            self.timer.stop()
            self.panel.orb.usage.setText("  App memory  ·  Paused")

    def show(self):
        try:
            dialog = UsageDialog(self.panel.window, self.sync)
            dialog.exec()
            dialog.deleteLater()
        except (OSError, sqlite3.Error):
            QMessageBox.warning(self.panel.window, "App memory", "Couldn’t read local app totals.")
