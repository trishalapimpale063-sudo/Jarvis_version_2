"""Shared searchable chat list for the orb sidebar and the older presets."""
from html import escape

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QPushButton, QScrollArea, QVBoxLayout, QWidget)

from memory import conversation_manager as history


class ChatList(QScrollArea):
    opened = pyqtSignal(str, str)
    removed = pyqtSignal(str)

    def __init__(self, chat, parent=None):
        super().__init__(parent)
        self.chat = chat
        self.items = []
        self.query = ""
        self.limit = 30
        self._keys = None
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumHeight(32)
        self.setStyleSheet("""
            QScrollArea, QWidget#history {border:none; background:transparent;}
            QScrollBar:vertical {background:transparent; width:5px}
            QScrollBar::handle:vertical {background:#393d46;border-radius:2px;min-height:24px}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
            QFrame#entry {border:none;background:transparent;border-radius:7px}
            QFrame#entry:hover {background:#1e2026}
            QFrame#entry[active="true"] {background:#192433}
            QPushButton {color:#c6c9d2; background:transparent; text-align:left; padding:0 6px;
                         font:13px 'Segoe UI'; border:none; border-radius:6px}
            QPushButton:hover,QPushButton:focus {color:white;background:#252932}
            QPushButton#trash {padding:0;text-align:center}
            QPushButton#trash:hover,QPushButton#trash:focus {background:#582b36}
        """)
        pane = QWidget()
        pane.setObjectName("history")
        self.box = QVBoxLayout(pane)
        self.box.setContentsMargins(0, 0, 2, 0)
        self.box.setSpacing(2)
        self.box.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(pane)
        self.groups = {}
        chat.history_changed.connect(self.reload)
        self.reload()

    def reload(self):
        self.groups = history.threads(history.load_conversation())
        self.render()

    def search(self, text):
        self.query = text.strip().casefold()
        self.limit = 30
        self.render()
        self.verticalScrollBar().setValue(0)

    def more(self):
        self.limit += 30
        self.render()

    def render(self):
        from .orb_chat import button, glyph
        entries = []
        for key, rows in reversed(self.groups.items()):
            if self.query and not any(self.query in str(row.get("content", "")).casefold() for row in rows):
                continue
            first = next((r for r in rows if r.get("role") == "user"), rows[0])
            title = " ".join(str(first.get("content") or "Conversation").split())
            entries.append((key, title, key == self.chat._thread_id))
            if len(entries) > self.limit:
                break
        keys = (self.query, self.limit, entries)
        if self._keys == keys:
            return
        self._keys = keys
        self.items.clear()
        while self.box.count():
            w = self.box.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        if not entries and self.query:
            empty = QLabel("No matching chats")
            empty.setStyleSheet("color:#959cac;padding:6px;font:13px 'Segoe UI'")
            self.box.addWidget(empty)
        for key, title, active in entries[:self.limit]:
            row = QFrame()
            row.setObjectName("entry")
            row.setProperty("active", active)
            row.setFixedHeight(34)
            layout = QHBoxLayout(row)
            layout.setContentsMargins(1, 1, 1, 1)
            layout.setSpacing(1)
            pick = button("", lambda _, k=key, t=title: self.opened.emit(k, t))
            pick.setFixedHeight(32)
            pick.setMinimumWidth(0)
            pick.setText(pick.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, 145).replace("&", "&&"))
            pick.setToolTip("<p>" + escape(title[:240]) + "</p>")
            pick.setAccessibleName(title[:120])
            layout.addWidget(pick, 1)
            trash = button("", lambda _, k=key: self.remove_chat(k))
            trash.setObjectName("trash")
            trash.setIcon(glyph(0xe74d, "#b9bdc8", 17))
            trash.setFixedSize(29, 30)
            trash.setToolTip("Delete chat")
            trash.setAccessibleName("Delete chat " + title[:100])
            layout.addWidget(trash)
            self.items.append(pick)
            self.box.addWidget(row)
        if len(entries) > self.limit:
            self.box.addWidget(button("Show older chats", self.more))

    def remove_chat(self, key):
        if self.chat.reply_in_progress():
            QMessageBox.information(self, "Reply in progress", "Finish or stop the reply before deleting a chat.")
            return
        rows = self.groups.get(key)
        if not rows:
            return
        check = QMessageBox(self)
        check.setWindowTitle("Delete chat?")
        check.setTextFormat(Qt.TextFormat.PlainText)
        check.setStyleSheet("""
            QMessageBox { background:#14161d; }
            QLabel { background:transparent; color:#c7cfdf; font:14px 'Segoe UI'; padding:5px 8px; min-width:310px; }
            QLabel#qt_msgbox_label { color:#f5f7ff; font:600 17px 'Segoe UI'; }
            QPushButton { min-width:74px; padding:7px 12px; text-align:center; color:white;
                          border-radius:7px; background:#282d39; border:1px solid #373e50; }
            QPushButton:hover { background:#394257; }
            QPushButton:focus { border:1px solid #87aeff; }
        """)
        check.setText("Delete this chat from history?")
        count = len(rows)
        title = " ".join(str(rows[0].get("content", "")).split())
        check.setInformativeText(f"“{title[:145]}{'…' if len(title) > 145 else ''}”\n\n"
                                 f"{count} message{'s' if count != 1 else ''} will be removed. This can’t be undone.")
        confirm = check.addButton("Delete", QMessageBox.ButtonRole.DestructiveRole)
        confirm.setStyleSheet("QPushButton{background:#ad3046; border-color:#ad3046;}"
                              "QPushButton:hover{background:#cb3a52;} QPushButton:focus{border-color:#ffbdca;}")
        cancel = check.addButton(QMessageBox.StandardButton.Cancel)
        check.setDefaultButton(cancel)
        check.setEscapeButton(cancel)
        check.exec()
        check.deleteLater()
        if check.clickedButton() is not confirm:
            return
        if self.chat.reply_in_progress() or not history.delete_thread(key, history.revision(rows)):
            self.reload()
            QMessageBox.warning(self, "Chat kept", "The chat changed or couldn’t be saved. Check the list and try again.")
            return
        self.removed.emit(key)
        self.chat.history_changed.emit()


def manage(orb):
    dialog = QDialog(orb.win)
    dialog.setWindowTitle("Manage chats")
    dialog.resize(365, 465)
    dialog.setStyleSheet("QDialog{background:#101012;color:white} QLineEdit{background:#191c21;"
                         "color:#f4f5fa;padding:8px;border:1px solid #343942;border-radius:6px}")
    layout = QVBoxLayout(dialog)
    search = QLineEdit()
    search.setPlaceholderText("Search chats")
    layout.addWidget(search)
    entries = ChatList(orb.chat)
    entries.opened.connect(lambda key, title: (orb.open_thread(key, title), dialog.accept()))
    entries.removed.connect(orb.deleted)
    search.textChanged.connect(entries.search)
    layout.addWidget(entries)
    dialog.exec()
    dialog.deleteLater()
