"""The Voice orb workspace uses the existing conversation, composer and session."""
from math import sin
from time import monotonic

from PyQt6.QtCore import QEvent, QEasingCurve, QObject, QPointF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QFrame, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QSizePolicy, QTextEdit, QVBoxLayout, QWidget,
)

from .voice_orb import avatar


def glyph(code, color="#c4c6ce", size=16):
    image = QPixmap(size * 2, size * 2)
    image.fill(Qt.GlobalColor.transparent)
    image.setDevicePixelRatio(2)
    painter = QPainter(image)
    font = QFont("Segoe Fluent Icons")
    font.setPixelSize(size - 2)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(0, 0, size, size, Qt.AlignmentFlag.AlignCenter, chr(code))
    painter.end()
    return QIcon(image)


def button(text, slot, icon=None):
    item = QPushButton(text)
    if slot:
        item.clicked.connect(slot)
    if icon:
        item.setIcon(glyph(icon))
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    return item


def label(text, style):
    item = QLabel(text)
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setStyleSheet("background: transparent; border: none; " + style)
    return item


def glow(target, radius, alpha):
    shadow = QGraphicsDropShadowEffect(target)
    shadow.setBlurRadius(radius)
    shadow.setColor(QColor(36, 117, 255, alpha))
    shadow.setOffset(0, 3)
    target.setGraphicsEffect(shadow)
    return shadow


PILL = """
QPushButton { color:#ebf1ff; background:transparent; border:1px solid rgba(190,214,255,70);
              border-radius:15px; padding:0 12px; font:13px 'Segoe UI'; }
QPushButton:hover, QPushButton:focus { background:rgba(100,160,255,45); border-color:#7ca9e9; }
QPushButton:pressed { background:#295ca6; }
QPushButton::menu-indicator { image:none; width:0; }
"""
PANEL = """
QFrame#orbSide {background:#101012; border-right:1px solid #222327;}
QPushButton {text-align:left; color:#c3c4c9; background:transparent; padding:0 10px;
             border:none; border-radius:7px; font:14px 'Segoe UI';}
QPushButton:hover, QPushButton:focus {background:#212226; color:white;}
QPushButton#start {background:#1e1e22; color:#fff; font-weight:500;}
QPushButton#start:hover {background:#292b31;}
QLineEdit {font:13px 'Segoe UI'; color:#ececf2; padding:0 9px;
           background:#161619; border:1px solid #27272c; border-radius:7px;}
QLineEdit:focus {border-color:#4872af;}
"""
COMPOSER = """
MessageComposer {
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0b0e14,stop:0.56 #122138,stop:1 #193b73);
    border:1px solid #203a61; border-top-color:#222934; border-radius:17px;
}
"""
EDITOR = """
QTextEdit {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #0b0e13,stop:1 #13233d);
           border:1px solid #2b394e; border-top-color:#35383e; border-radius:12px;
           padding:10px; color:#f0f3f9; selection-background-color:#305bad; font:15px 'Segoe UI';}
QTextEdit:focus {border-color:#436da5;}
"""
SEND = """
QPushButton {color:#185bcc; background:#fafcff; border:0; border-radius:16px; font:600 14px 'Segoe UI';}
QPushButton:hover {background:#d9eaff;} QPushButton:pressed {background:#a8caff;}
"""
CARD = """
QPushButton {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #13151a,stop:.55 #101a2c,stop:1 #172b4d);
             border:1px solid #232e41; border-radius:12px;}
QPushButton:hover, QPushButton:focus {border-color:#456a9f;
    background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #141b28,stop:1 #1b3b70);}
QPushButton:pressed {background:#162847;}
"""
ACTIONS = (
    (0xe721, "Deep Dive Research", "Explore a topic, compare sources and build a clear outline.",
     "Help me research this topic. Outline the main questions and flag claims that need sources.\n\nTopic: "),
    (0xe943, "Code & Development", "Plan a feature, explain code or work through a bug.",
     "Help me work through this coding task. Start by explaining the approach.\n\nTask: "),
    (0xe9d2, "Market Intelligence", "Compare trends, costs and assumptions behind a decision.",
     "Compare the market opportunities and risks using the evidence I provide.\n\nDetails: "),
)


class Suggestion(QPushButton):
    def __init__(self, action, parent):
        super().__init__(parent)
        symbol, title, description, self.prompt = action
        self.setStyleSheet(CARD)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(title)
        self.setToolTip(description)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(4)
        badge = QLabel()
        badge.setFixedSize(32, 32)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setPixmap(glyph(symbol, "#ffffff", 21).pixmap(21, 21))
        badge.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #5ba6ff,stop:1 #1548c0);"
                            "border:1px solid #447fdf; border-radius:16px;")
        glow(badge, 18, 150)
        self.title = label(title, "color:#f2f5fd; font:600 14px 'Segoe UI';")
        self.detail = label(description, "color:#a9b6cb; font:12px 'Segoe UI';")
        self.detail.setWordWrap(True)
        for child in (badge, self.title, self.detail):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(child)
        layout.addStretch()


class WaitingDots(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(62, 25)
        self.setAccessibleName("Thinking")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.hide()

    def showEvent(self, event):
        if self.interval:
            self.timer.start(self.interval)

    def hideEvent(self, event):
        self.timer.stop()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            beat = sin(monotonic() * 6 - i * 1.3) if self.interval else 0
            p.setBrush(QColor(55, 135, 255, round(165 + 85 * beat)))
            p.drawEllipse(QPointF(10 + i * 16, 12 - beat * 2), 5., 5.)
        p.end()


class OrbChat(QObject):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.win = win = panel.window
        self.chat = win._chat_area
        self.composer = win._composer
        self.surface = win._chat_overlay
        self.active = False
        self.progress = 0.
        self._changes = []
        self._intro = QVariantAnimation(self)
        self._intro.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._intro.valueChanged.connect(self._position)
        self._opening = QVariantAnimation(self)
        self._opening.setStartValue(0.)
        self._opening.setEndValue(1.)
        self._opening.setDuration(820)
        self._opening.valueChanged.connect(self._reveal)
        self._entrance = 1.
        self._opened = False
        self._build_sidebar()
        self._build_header()
        self.hero = QWidget(self.surface)
        self.hero.setStyleSheet("background:transparent")
        self.hero_opacity = QGraphicsOpacityEffect(self.hero)
        self.hero.setGraphicsEffect(self.hero_opacity)
        title_layout = QVBoxLayout(self.hero)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(2)
        self.title = label("Where Ideas Take Flight", "color:#fafafa; font:500 34px 'Segoe UI Variable Display';")
        self.caption = label("", "color:#a7a8b0; font:14px 'Segoe UI';")
        for item in (self.title, self.caption):
            title_layout.addWidget(item, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.cards = []
        for action in ACTIONS:
            card = Suggestion(action, self.surface)
            card.clicked.connect(lambda _, c=card: self._suggest(c))
            self.cards.append(card)
        self.tools = button(" Tools", None, 0xe9e9)
        self.tools.setParent(self.composer)
        self.tools.setMenu(panel.button.menu())
        self.tools.setFixedHeight(31)
        self.tools.setStyleSheet(PILL)
        for item in (self.hero, self.top, self.side, self.tools, *self.cards):
            item.hide()
        self.surface.installEventFilter(self)
        self.composer.installEventFilter(self)
        self.composer.edit.installEventFilter(self)
        self.chat.message_added.connect(self._on_message)
        self.chat.stream_changed.connect(self._stream_changed)
        self.chat.history_loaded.connect(self._history_loaded)
        self.rename(win._assistant_name)

    def _build_sidebar(self):
        self.side = QFrame()
        self.side.setObjectName("orbSide")
        self.side.setStyleSheet(PANEL)
        self.side.setFixedWidth(232)
        self.win._body_layout.insertWidget(0, self.side)
        layout = QVBoxLayout(self.side)
        layout.setContentsMargins(15, 17, 15, 14)
        layout.setSpacing(4)
        heading = QHBoxLayout()
        logo = self.logo = label("", "")
        logo.setPixmap(avatar(32))
        heading.addWidget(logo)
        self.brand = label("", "font:600 19px 'Segoe UI'; color:#f5f7ff;")
        self.brand.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        heading.addWidget(self.brand, 1)
        collapse = button("", self._collapse, 0xe700)
        collapse.setFixedSize(34, 32)
        collapse.setToolTip("Hide sidebar")
        heading.addWidget(collapse)
        layout.addLayout(heading)
        layout.addSpacing(10)
        self.start = button("  New Chat", self.win._start_new_chat, 0xe70f)
        self.start.setObjectName("start")
        self.explore = button("  Explore agents", self.panel.agents, 0xe774)
        for item in (self.start, self.explore, button("  My notes", self.panel.notes, 0xe8b7)):
            item.setFixedHeight(38)
            layout.addWidget(item)
        layout.addSpacing(17)
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet("background:#27272b;")
        layout.addWidget(rule)
        layout.addSpacing(11)
        row = QHBoxLayout()
        row.addWidget(label("Chats", "font:600 14px 'Segoe UI'; color:#edeef2;"), 1)
        self.history_button = button("", self._history, 0xe81c)
        self.history_button.setFixedSize(36, 32)
        self.history_button.setToolTip("Open conversation history")
        row.addWidget(self.history_button)
        layout.addLayout(row)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(32)
        self.search.setPlaceholderText("Search chats")
        self.search.textChanged.connect(self._search)
        layout.addWidget(self.search)
        from .chat_history import ChatList, manage
        self.entries = ChatList(self.chat)
        self.entries.opened.connect(self.open_thread)
        self.entries.removed.connect(self.deleted)
        self._recent = self.entries.items
        self.win._sidebar.manage_chats.clicked.connect(lambda: manage(self))
        layout.addWidget(self.entries, 1)
        self.usage = button("  App memory", self.panel.app_memory, 0xe9d9)
        self.usage.setFixedHeight(38)
        layout.addWidget(self.usage)
        self.freefall = button("  Freefall", self.panel.freefall, 0xe7c1)
        self.freefall.setToolTip("Freefall mode on/off: the Freefall agent does what you ask on the whole desktop. "
                                 "Esc twice stops a task.")
        self.freefall.setFixedHeight(38)
        layout.addWidget(self.freefall)
        self.settings = button("  Settings", self.win._open_settings_hub, 0xe713)
        self.settings.setFixedHeight(40)
        layout.addWidget(self.settings)
        layout.addWidget(label("By FatihMakes", "color:#83848b; padding-left:10px; font:11px 'Segoe UI';"))

    def _build_header(self):
        self.top = QWidget(self.surface)
        self.top.setStyleSheet("background:transparent")
        row = QHBoxLayout(self.top)
        row.setContentsMargins(16, 0, 16, 0)
        self.expand = button("", self._collapse, 0xe700)
        self.expand.setToolTip("Show sidebar")
        self.expand.hide()
        self.selector = button("", None)
        self.selector.setMenu(self.panel.button.menu())
        self.selector.setMaximumWidth(210)
        self.selector.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.topic = label("", "color:#b8b9c2; font:13px 'Segoe UI';")
        self.topic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.topic.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.copy = button("", self._copy_reply, 0xe8c8)
        self.copy.setToolTip("Copy latest reply")
        self.prefs = button(" Customize", self._customize, 0xe790)
        for item in (self.expand, self.selector, self.topic, self.copy, self.prefs):
            if item is not self.topic:
                item.setStyleSheet(PILL)
                item.setFixedHeight(32)
            row.addWidget(item, 1 if item is self.topic else 0)

    def _customize(self):
        self.win._open_settings_hub()
        self.win._settings_modal._select_tab(1)

    def _copy_reply(self):
        for message in reversed(self.chat._message_widgets):
            if message._role == "assistant" and message is not self.chat._stream_w and not getattr(message, "welcome", False):
                QApplication.clipboard().setText(message._content)
                self.panel.notify("Reply copied")
                return

    def _suggest(self, card):
        edit = self.composer.edit
        if not edit.toPlainText().strip():
            edit.setPlainText(card.prompt)
            edit.moveCursor(edit.textCursor().MoveOperation.End)
        else:
            edit.insertPlainText(card.prompt)
        edit.setFocus()

    def _collapse(self):
        self.side.setVisible(self.side.isHidden())
        self.expand.setVisible(self.side.isHidden())

    def rename(self, name):
        self.brand.setText(name)
        self.brand.setToolTip(name)
        self.selector.setText(self.selector.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 150) + "  ⌄")
        self.selector.setToolTip(f"{name} tools and experience settings")
        self.caption.setText(f"Ask, explore, and co-create with {name}.")
        if self.panel.mini:
            self.panel.mini.setWindowTitle(f"{name} floating assistant")

    def _busy(self):
        if self.chat.reply_in_progress():
            self.panel.notify("Finish or stop the current reply first.")
            return True
        return False

    def _history(self):
        if not self._busy():
            self.search.clear()
            self.chat.load_persistent_history(self.win._assistant_name)
            self.topic.setText("Chat history")
            self.entries.render()
            self._move(1.)

    def _search(self, text):
        self.entries.search(text)

    def open_thread(self, key, title):
        if self._busy():
            return
        self.search.clear()
        self.win._sidebar._search_box.clear()
        self.win._prime_agent = self.win._prime_scope = None
        self.composer.edit.setPlaceholderText(f"Ask {self.win._assistant_name} anything…")
        self.composer._clear_attached_file()
        self.win._current_file = None
        self.chat.load_persistent_history(self.win._assistant_name, key)
        self.topic.setText(self.topic.fontMetrics().elidedText(
            title, Qt.TextElideMode.ElideRight, max(80, self.surface.width() - 400)))
        self.entries.render()
        if self.active:
            self._move(1., instant=True)

    def deleted(self, key):
        if self.chat._thread_id == key:
            draft = self.composer.edit.toPlainText()
            self.win._start_new_chat()
            if draft:
                self.composer.edit.setPlainText(draft)
        elif not self.chat._thread_id:
            self.chat.load_persistent_history(self.win._assistant_name)
            if not self.chat._loaded_rows and self.active:
                self._move(0.)

    def new_chat(self):
        if self._busy():
            return
        self.search.clear()
        self.chat.clear_chat_view()
        self.entries.render()
        self.topic.clear()
        self.win._prime_agent = self.win._prime_scope = None
        self.composer.edit.setPlaceholderText(f"Ask {self.win._assistant_name} anything…")
        self.composer.edit.clear()
        self.composer._clear_attached_file()
        self.win._current_file = None
        self.composer.edit.setFocus()
        self._move(0.)

    def _history_loaded(self):
        if self.active:
            for message in self.chat._message_widgets:
                self._style_message(message)
            self.entries.render()

    def _on_message(self, message):
        if not self.active:
            return
        self._style_message(message)
        if message._role == "user":
            self.search.clear()
            self.topic.setText(self.topic.fontMetrics().elidedText(" ".join(message._content.split()),
                               Qt.TextElideMode.ElideRight, max(80, self.surface.width() - 400)))
        conversation = message._role in ("user", "assistant") and not getattr(message, "welcome", False)
        if conversation or message._content.startswith(("ERR:", "FILE:")):
            self._move(1.)
        if self.panel.prefs.power != "Still" and message._role != "system":
            fade = QGraphicsOpacityEffect(message)
            message.setGraphicsEffect(fade)
            animation = QVariantAnimation(message)
            animation.setStartValue(.05)
            animation.setEndValue(1.)
            animation.setDuration(270)
            animation.valueChanged.connect(fade.setOpacity)
            animation.finished.connect(lambda: message.setGraphicsEffect(None) if message.graphicsEffect() is fade else None)
            animation.start()
            message._arrival = animation

    def _move(self, target, instant=False):
        if self._opening.state() == QVariantAnimation.State.Running:
            self._opening.stop()
            self._entrance = 1.
        if self._intro.state() == QVariantAnimation.State.Running and self._intro.endValue() == target and not instant:
            return
        self._intro.stop()
        if instant or self.panel.prefs.power == "Still" or self.progress == target:
            self._position(target)
            return
        self._intro.setStartValue(self.progress)
        self._intro.setEndValue(target)
        self._intro.setDuration(470 if self.panel.prefs.power == "Normal" else 260)
        self._intro.start()

    def eventFilter(self, source, event):
        if getattr(self, "active", False):
            if source is self.surface and event.type() == QEvent.Type.Show and not self._opened:
                self._opened = True
                if self.panel.prefs.power != "Still" and self.progress == 0:
                    self._reveal(0.)
                    self._opening.start()
            elif source is self.surface and event.type() == QEvent.Type.Resize:
                self._position(self.progress)
            elif source is self.composer and event.type() == QEvent.Type.LayoutRequest:
                self._position(self.progress)
            elif source is self.composer.edit and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
                self.shadow.setColor(QColor(38, 116, 255, 150 if event.type() == QEvent.Type.FocusIn else 87))
        return False

    def _reveal(self, value):
        self._entrance = value
        self._position(self.progress)

    def _position(self, progress):
        if not self.active:
            return
        self.progress = progress
        w, h = self.surface.width(), self.surface.height()
        self.top.setGeometry(0, 0, w, 57)
        short = h < 590
        home_width = min(840, w - max(48, round(w * .13)))
        width = round(home_width + (min(920, w - 42) - home_width) * progress)
        left = (w - width) // 2
        edit = self.composer.edit
        rest = round((88 if short else 116) * (1 - progress) + 52 * progress)
        if getattr(edit, "rest_height", None) != rest:
            edit.rest_height = rest
            edit._adjust_height()
        height = edit.height() + 61 + (29 if not self.composer._file_chip.isHidden() else 0)
        home_y = round(h * .505 - height * .5)
        if short:
            home_y = max(home_y, 173)
        arrival = max(0., 1 - self._entrance * 1.4) ** 3
        y = round(home_y * (1 - progress) + (h - height - 20) * progress + 68 * arrival)
        self.composer.setGeometry(left, y, width, height)
        self.chat.setGeometry(left - 5, 55, width + 10, max(40, y - 66))
        self.chat.setVisible(progress > .38)
        if self.topic.property("visibleTopic") != (progress > .5):
            self.topic.setProperty("visibleTopic", progress > .5)
            self.topic.setStyleSheet("background:transparent; font:13px 'Segoe UI'; color:" +
                                      ("#b8b9c2" if progress > .5 else "transparent") + ";")
        self.copy.setVisible(progress > .5)
        hero_y = max(97, round(home_y * .65) - 12) - round(progress * 48 - arrival * 15)
        self.hero_opacity.setOpacity(min(1., self._entrance * 2.1) * max(0., 1 - progress * 2))
        self.hero.setGeometry(2, hero_y, w - 4, 72)
        self.hero.setVisible(progress < .6 and h > 390)
        radius = min(39, max(22, (hero_y - 54) * .38)) * (1 - progress) * (1 - arrival * .7)
        self.panel.canvas.orb_position = (w / 2, hero_y - radius - 10, radius if h > 390 else 0)
        self.panel.canvas.update()
        card_height = min(144, max(95, int(h * .195)))
        card_top = h - card_height - max(26, int(h * .071)) + round(progress * 114)
        cell = (home_width - 24) // 3
        for i, card in enumerate(self.cards):
            enter = max(0., min(1., (self._entrance - .18 - i * .09) / .64))
            offset = round((1 - enter) ** 3 * (card_height + h * .08))
            card.setGeometry((w - home_width) // 2 + i * (cell + 12), card_top + offset, cell, card_height)
            card.detail.setVisible(card_height >= 115 and cell > 196)
            card.setVisible(progress < .33 and card_top + offset > y + height + 12)
        for message in self.chat._message_widgets:
            if message._role == "user":
                self._size_bubble(message, width)

    @staticmethod
    def _size_bubble(message, width):
        natural = max((message.fontMetrics().horizontalAdvance(line[:180]) for line in
                       message._content.splitlines()[:60]), default=0)
        message.setFixedWidth(min(max(100, round(natural * 1.25) + 50), max(210, round(width * .59))))

    def _style_message(self, message):
        if message._orb_mode:
            return
        message._orb_mode = True
        message._original = [(item, item.styleSheet(), item.font()) for item in
                             (message, message._name_lbl, message._time_lbl, message._copy_btn)]
        if getattr(message, "welcome", False):
            message.hide()
        if message._role == "user":
            message.setStyleSheet("ChatMessageWidget {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                                  "stop:0 #10141c,stop:1 #173563); border:1px solid #223d69; border-radius:12px;}")
            self.chat._msg_lay.setAlignment(message, Qt.AlignmentFlag.AlignRight)
            self._size_bubble(message, self.chat.width())
            message._name_lbl.hide()
            message._time_lbl.hide()
            message._copy_btn.hide()
        elif message._role == "assistant":
            message.setStyleSheet("ChatMessageWidget {background:transparent;border:0;}")
            message._name_lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
            message._name_lbl.setStyleSheet("color:#f4f5f9;background:transparent;")
            message.rename(self.win._assistant_name)
            message._time_lbl.hide()
            message._copy_btn.setStyleSheet("QPushButton{font:12px 'Segoe UI';color:#9ca6bb;border:0;background:transparent;}"
                                            "QPushButton:hover{color:white;}")
            header = message.layout().itemAt(0).layout()
            if not hasattr(message, "_avatar"):
                message._avatar = label("", "")
                message._avatar.setPixmap(avatar(28))
                header.insertWidget(0, message._avatar)
                message._dots = WaitingDots(message)
                message._dots.interval = 0
                header.insertWidget(2, message._dots)
            message._avatar.show()
            self.update_dots(message)
        for item in message._body_widgets:
            if isinstance(item, QTextEdit):
                item.setFont(QFont("Segoe UI", 11))

    def _restore_message(self, message):
        if not message._orb_mode:
            return
        message._orb_mode = False
        for item, sheet, font in message._original:
            item.setStyleSheet(sheet)
            item.setFont(font)
        message._original.clear()
        message._name_lbl.show()
        message._time_lbl.show()
        message._copy_btn.show()
        if hasattr(message, "_avatar"):
            message._avatar.hide()
            message._dots.hide()
        if getattr(message, "welcome", False):
            message.show()
        self.chat._msg_lay.setAlignment(message, Qt.AlignmentFlag(0))
        message.setMinimumWidth(0)
        message.setMaximumWidth(16777215)
        message.rename(self.win._assistant_name)
        for item in message._body_widgets:
            if isinstance(item, QTextEdit):
                item.setFont(QFont("Segoe UI", 9))
                item.show()

    def _stream_changed(self, message):
        if self.active and hasattr(message, "_dots"):
            self.update_dots(message)

    def refresh(self, state):
        from core.freefall_agent import AGENT as _freefall
        if _freefall.active != getattr(self, "_freefall_on", False):
            self._freefall_on = _freefall.active
            self.freefall.setText("  Freefall · on (click to stop)" if _freefall.active else "  Freefall")
        stream = self.chat._stream_w
        if state in {"SPEAKING", "LISTENING", "THINKING"} and self.progress == 1.:
            if self.panel.prefs.power != "Still" and self.logo.isVisible() and not self.win.isMinimized():
                self.logo.setPixmap(avatar(32, monotonic(), self.panel.state.amplitude(state), state))
        self.copy.setEnabled(any(m._role == "assistant" and m is not stream and not getattr(m, "welcome", False)
                                 for m in self.chat._message_widgets))

    def update_dots(self, message):
        from .preferences import POWER
        waiting = message is self.chat._stream_w and message._content in ("…", "*Thinking…*", "*Thinking...*")
        message._dots.interval = POWER[self.panel.prefs.power]
        message._dots.setVisible(waiting)
        for item in message._body_widgets:
            item.setVisible(not waiting)

    def enable(self):
        if self.active:
            self._move(round(self.progress), instant=True)
            return
        self.active = True
        self.chat.align_bottom(True)
        win, composer = self.win, self.composer
        for item in (win._title_lbl.parentWidget(), win._scan_rule, win._footer, win._sidebar):
            item.hide()
        self.side.show()
        self.expand.hide()
        self.top.show()
        self.surface.layout().setEnabled(False)
        for widget in (composer, composer.edit, composer._attach_btn, composer._mic_btn, composer._send_btn,
                       composer._intr_btn):
            self._changes.append((widget, widget.styleSheet(), widget.minimumSize(), widget.maximumSize(),
                                  widget.text() if isinstance(widget, QPushButton) else None))
        composer._orb_mode = True
        composer.setStyleSheet(COMPOSER)
        composer.edit.setStyleSheet(EDITOR)
        composer._controls.removeWidget(composer.edit)
        composer.layout().insertWidget(1, composer.edit)
        composer._controls.insertWidget(1, self.tools)
        composer._controls.insertStretch(2, 1)
        self.tools.show()
        composer._stat_pill.hide()
        composer._wave_lbl.hide()
        composer.layout().setContentsMargins(10, 9, 10, 10)
        composer.layout().setSpacing(8)
        composer._attach_btn.setText(" Attach")
        composer._attach_btn.setIcon(glyph(0xe723, "#ffffff"))
        composer._attach_btn.setFixedSize(89, 31)
        composer._mic_btn.setFixedSize(87, 31)
        composer._mic_btn.setIcon(glyph(0xe720, "#ffffff"))
        composer._intr_btn.setText("Stop")
        for item in (composer._attach_btn, composer._mic_btn, composer._intr_btn):
            item.setStyleSheet(PILL)
        composer._update_mic_btn_style()
        composer._send_btn.setFixedSize(88, 32)
        composer._send_btn.setText("Send  ➤")
        composer._send_btn.setStyleSheet(SEND)
        self.shadow = glow(composer, 42, 87)
        self._chat_head = self.chat.layout().itemAt(0).layout()
        for i in range(self._chat_head.count()):
            widget = self._chat_head.itemAt(i).widget()
            if widget:
                widget.hide()
        self._history_loaded()
        self._move(self.progress, instant=True)

    def disable(self):
        self.active = False
        self._intro.stop()
        self._opening.stop()
        self._entrance = 1.
        self.chat.align_bottom(False)
        self.panel.canvas.orb_position = None
        for item in (self.side, self.top, self.hero, self.tools, *self.cards):
            item.hide()
        win, composer = self.win, self.composer
        for item in (win._title_lbl.parentWidget(), win._scan_rule, win._footer, win._sidebar, self.chat):
            item.show()
        for message in self.chat._message_widgets:
            self._restore_message(message)
        for i in range(self._chat_head.count()):
            widget = self._chat_head.itemAt(i).widget()
            if widget:
                widget.show()
        composer._orb_mode = False
        composer.setGraphicsEffect(None)
        composer.layout().removeWidget(composer.edit)
        composer._controls.takeAt(2)
        composer._controls.removeWidget(self.tools)
        composer._controls.insertWidget(1, composer.edit, 1)
        composer.layout().setContentsMargins(12, 8, 12, 8)
        composer.layout().setSpacing(6)
        composer._stat_pill.show()
        composer._wave_lbl.show()
        for item, style, minimum, maximum, text in self._changes:
            item.setStyleSheet(style)
            item.setMinimumSize(minimum)
            item.setMaximumSize(maximum)
            if text is not None:
                item.setText(text)
                item.setIcon(QIcon())
        self._changes.clear()
        composer.edit.rest_height = 38
        composer.edit._adjust_height()
        composer._update_mic_btn_style()
        self.surface.layout().setEnabled(True)
        self.surface.layout().invalidate()
        self.surface.layout().activate()
