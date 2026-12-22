"""Windows tray and command surface. Execution stays in JarvisLive and Brain."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import threading
from time import monotonic

from PyQt6.QtCore import Qt, QObject, QTimer, pyqtSignal, QRect
from PyQt6.QtGui import QAction, QCursor, QIcon, QKeySequence, QShortcut, QColor, QPainter, QPen
from PyQt6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QVBoxLayout, QLineEdit,
    QLabel, QPushButton, QWidget, QSystemTrayIcon, QMenu, QStyle, QDialog, QFormLayout,
    QComboBox, QDialogButtonBox, QCheckBox, QMessageBox, QTabWidget, QPlainTextEdit)
from core import delivery, speech_names
from ultimate.hotkey import PressShortcut

CONFIG = Path(__file__).resolve().parents[1]/"config"/"desktop.json"
MODES = ("Push to talk",)
KEYS = ("Ctrl+Space",)
LANGS = ("Automatic", "English preferred", "Hindi preferred", "Kannada preferred")
REPLIES = ("English", "Hindi", "Kannada", "Follow my spoken language")
POWER = ("Eco", "Balanced", "Performance")
DEFAULT = dict(mode=MODES[0], shortcut=KEYS[0], language=LANGS[1], reply=REPLIES[0], power=POWER[1])


def load_options():
    try:
        data = json.loads(CONFIG.read_text(encoding="utf8"))
        if isinstance(data,dict):
            return {**DEFAULT, **data, **{k:DEFAULT[k] for k,v in zip(DEFAULT,(MODES,KEYS,LANGS,REPLIES,POWER))
                                         if data.get(k) not in v}}
    except (OSError,ValueError):
        pass
    return DEFAULT.copy()


def save_options(options):
    CONFIG.parent.mkdir(exist_ok=True)
    tmp=CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(options,ensure_ascii=False,indent=2), encoding="utf8")
    tmp.replace(CONFIG)


def foreground():
    if os.name != "nt":
        return 0
    user=ctypes.windll.user32
    user.GetForegroundWindow.restype=wintypes.HWND
    return user.GetForegroundWindow() or 0


def restore(handle, own):
    if handle and handle != own and foreground() in (0, own):
        user=ctypes.windll.user32
        hwnd=wintypes.HWND(handle)
        if user.IsWindow(hwnd) and user.IsWindowVisible(hwnd):
            user.SetForegroundWindow(hwnd)


def location(bounds, width, height):
    return (bounds.left()+max(0,(bounds.width()-width)//2),
            max(bounds.top(),bounds.bottom()-height-25))


class Meter(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(30,28)
        self.values=deque([0.]*7,maxlen=7)

    def sample(self,level):
        self.values.append(level)
        self.update()

    def paintEvent(self, event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#78deff"),2.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
        for i,v in enumerate(self.values):
            h=1+int(v*10)
            painter.drawLine(3+i*4,14-h,3+i*4,14+h)


STYLE="""
QFrame#shell {background: rgba(12,22,36,248);border:1px solid #36637d;border-radius:18px}
QLineEdit {background:transparent; border:none; color:#f2f8ff;font: 12pt 'Segoe UI';padding:5px}
QLabel {color:#a1bfd5; font: 9pt 'Segoe UI';background:transparent}
QPushButton {color:#e2edf6;border:1px solid #324860;border-radius:11px;padding:6px 11px;
             background:#16273b;font:9pt 'Segoe UI'}
QPushButton:hover {background:#234057;border-color:#568aab}
QPushButton:checked,QPushButton#go {background:#79dcff;color:#072331;border-color:#79dcff}
QPushButton#stop {color:#ffaea4}
QPlainTextEdit {background:#101c2b;color:#e3f3ff;font:10pt 'Segoe UI';border:0;padding:4px}
"""


class Bar(QWidget):
    def __init__(self, desk):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("JARVIS command bar")
        self.setStyleSheet(STYLE)
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        box=QFrame(objectName="shell")
        outer.addWidget(box)
        col=QVBoxLayout(box)
        col.setContentsMargins(16,12,16,13)
        row=QHBoxLayout()
        self.meter=Meter()
        row.addWidget(self.meter)
        self.edit=QLineEdit(placeholderText="Type a command or hold the shortcut")
        self.edit.setMaxLength(8000)
        self.edit.returnPressed.connect(desk.enter)
        row.addWidget(self.edit,1)
        def button(title, action, layout, toggle=False):
            btn=QPushButton(title)
            btn.setAutoDefault(False)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setCheckable(toggle)
            if action:
                btn.clicked.connect(action)
            layout.addWidget(btn)
            return btn
        self.go=button("Run  ↵",desk.enter,row)
        self.go.setObjectName("go")
        col.addLayout(row)
        self.spellings=QComboBox()
        self.spellings.setAccessibleName("Correct the podcast name")
        self.spellings.activated.connect(desk.correct_name)
        self.spellings.hide()
        col.addWidget(self.spellings)
        self.edit.textEdited.connect(lambda _:self.spellings.hide())
        self.heard=QLabel()
        self.heard.setTextFormat(Qt.TextFormat.PlainText)
        self.heard.setWordWrap(True)
        self.heard.hide()
        col.addWidget(self.heard)
        self.edit.textEdited.connect(lambda _:self.transcript(""))
        self.answer=QPlainTextEdit(readOnly=True)
        self.answer.setFixedHeight(122)
        self.answer.hide()
        col.addWidget(self.answer)
        self.info=QLabel("Hold Ctrl+Space to talk. Release either key to stop.")
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        col.addWidget(self.info)
        actions=QHBoxLayout()
        self.mic=QLabel("Mic off")
        self.mic.setToolTip("Only active while you hold Ctrl+Space")
        actions.addWidget(self.mic)
        self.speak=button("Silent",None,actions,True)
        self.speak.toggled.connect(lambda on:self.speak.setText("Speak" if on else "Silent"))
        self.screen=button("Screen",None,actions,True)
        self.screen.setToolTip("Include permitted context from the previous window for one question")
        actions.addStretch()
        button("Tasks",desk.tasks,actions)
        button("Cancel",desk.cancel,actions).setObjectName("stop")
        button("Settings",desk.settings,actions)
        button("×",desk.dismiss,actions).setAccessibleName("Dismiss")
        col.addLayout(actions)
        self.esc=QShortcut(QKeySequence("Escape"),self,activated=desk.dismiss)
        self.setFixedWidth(632)
        self.screen_bounds=QRect(0,0,1024,768)

    def place(self):
        self.layout().activate()
        self.adjustSize()
        self.move(*location(self.screen_bounds,self.width(),self.height()))

    def status(self,text):
        self.info.setText(str(text)[:210])
        self.place()

    def transcript(self,text):
        self.heard.setText(("Heard · "+text[:180]+("…" if len(text)>180 else "")) if text else "")
        self.heard.setVisible(bool(text))
        self.place()

    def result(self,text):
        self.answer.setPlainText(str(text)[:16000])
        self.answer.setVisible(bool(text))
        self.place()


class Desktop(QObject):
    bound=pyqtSignal(object)
    update=pyqtSignal(str,str,str)
    def __init__(self,ui,options):
        super().__init__(ui._win)
        self.ui,self.options=ui,dict(options,mode=MODES[0],shortcut=KEYS[0])
        from core import languages
        languages.configure(options["reply"])
        self.host=None
        self.origin=0
        self.key=self.latest=""
        self.draft=""
        self.enrolling=None          # voice-print summaries while an explicit enrolment is running
        self.live_partial=False
        self.preview_text=""
        self.preview_at=0.
        self.jobs={}
        self.operations={}
        self.manager=None
        self.history=deque(maxlen=24)
        self.timings=deque(maxlen=200)
        from ultimate.resources import Resources
        self.resources=Resources(self)
        from core.local_dictation import LocalSpeech
        self.dictation=LocalSpeech()
        try:
            self.names=speech_names.vocabulary(self.options.get("speech_names",""))
        except ValueError:
            self.names=()
        self.dictation.hints=speech_names.hints(self.names)
        self.speech=ThreadPoolExecutor(2,thread_name_prefix="dictation")
        self.stop_speech=threading.Event()
        self.bar=Bar(self)
        self.update.connect(self.on_update)
        self.bound.connect(self.attach)
        self.timer=QTimer(self,interval=65)
        self.timer.timeout.connect(self.pulse)
        self.app=QApplication.instance()
        self.hotkey=PressShortcut(ui._win,self.begin,self.finish,self.abort,hotkey_id=0x4A59,hold_ms=110)
        self.hotkey.tap=self.open
        if os.name=="nt":
            ctypes.windll.user32.SetPropW(wintypes.HWND(int(ui._win.winId())),"JarvisPrimeDashboard",wintypes.HANDLE(1))
        self.app.installNativeEventFilter(self.hotkey)
        self.tray=QSystemTrayIcon(self)
        icon=ui._win.windowIcon()
        self.tray.setIcon(icon if not icon.isNull() else self.app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        self.menu=QMenu()
        self.menu.addAction("Command bar",self.open)
        self.menu.addAction("Show dashboard",self.dashboard)
        self.menu.addAction("Background tasks and history",self.tasks)
        self.menu.addAction("Command settings",self.settings)
        from ultimate.ambient import Ambient
        self.ambient=Ambient(self)
        from ultimate.guidance import Guide
        self.guide=Guide(self)
        self.menu.addSeparator()
        self.menu.addAction("Quit",self.app.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_activated)
        if self.tray.isSystemTrayAvailable():
            self.tray.show()
        else:
            ui._win.show()
        self.register()
        ui._win._confirm_sig.connect(lambda *_:self.dashboard())

    @property
    def continuous(self):
        return False

    def microphone_held(self):
        return bool(self.key and self.hotkey.capture_held())

    def indicate_mic(self,active):
        self.bar.mic.setText("Mic on" if active else "Mic off")
        if hasattr(self.ui._win,"indicate_hold"):
            self.ui._win.indicate_hold(active)

    def tray_activated(self,reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,QSystemTrayIcon.ActivationReason.DoubleClick):
            self.dashboard()

    def dashboard(self):
        window=self.ui._win
        if window.isMinimized():
            window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
        window.show()
        window.raise_()
        window.activateWindow()

    def tasks(self):
        from ultimate.jobs import Jobs
        if self.manager is None:
            self.manager=Jobs(self)
        self.manager.showNormal()
        self.manager.raise_()
        self.manager.activateWindow()

    def register(self):
        key=self.options["shortcut"]
        error=self.hotkey.register(key)
        self.tray.setToolTip("JARVIS · "+self.options["mode"]+" · "+key)
        self.ambient.indicate()
        if error:
            self.tray.showMessage("Shortcut unavailable","Ctrl+Space is already in use. Release it in the other app and restart JARVIS.")
        return error

    def attach(self,host):
        self.host=host
        self.indicate_mic(False)

    def open(self):
        self.guide.stop()
        started=monotonic()
        win=foreground()
        if win and win!=int(self.bar.winId()):
            self.origin=win
        screen=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        self.bar.screen_bounds=screen.availableGeometry()
        self.bar.setFixedWidth(min(632,max(300,self.bar.screen_bounds.width()-28)))
        self.bar.place()
        self.bar.show()
        self.bar.raise_()
        self.bar.activateWindow()
        self.bar.edit.setFocus()
        self.timings.append(("show_ms",1000*(monotonic()-started)))

    def dismiss(self):
        self.abort()
        self.bar.spellings.hide()
        self.bar.transcript("")
        self.enrolling=None
        self.latest=""
        self.bar.screen.setChecked(False)
        self.bar.speak.setChecked(False)
        own=int(self.bar.winId())
        self.bar.hide()
        restore(self.origin,own)

    def kick(self):
        h=self.host
        if h and h._loop and not h._loop.is_closed():
            h._loop.call_soon_threadsafe(h._mic_restart_event.set)

    def begin(self):
        if self.key:
            return False
        if not self.bar.isVisible():
            self.open()
        self.bar.result("")
        h=self.host
        if not h:
            self.bar.status("Starting voice services. You can type here.")
            return False
        if getattr(h.ui,"freefall_listening",False) or h._phone_active or not h._ultimate._input_desktop_available():
            self.bar.status("Desktop mic unavailable. Type here.")
            return False
        self.stop_speech.set()
        if h._is_speaking:
            h._request_ui_interrupt()
        self.key=h.command_audio.begin()
        if not self.key:
            return False
        self.latest=self.key
        self.bar.spellings.hide()
        self.preview_text=""
        self.bar.transcript("")
        self.draft=self.bar.edit.text()
        self.bar.edit.clear()
        self.bar.edit.setReadOnly(True)
        self.indicate_mic(True)
        self.bar.mic.setText("Starting mic…")
        self.bar.status("Keep holding Ctrl+Space. Speak when you see Mic on.")
        # Avoid making short commands wait behind a second full model pass.
        self.preview_at=monotonic()+4.
        self.timer.start()
        if not self.continuous:
            self.kick()
        if self.enrolling is None and self.microphone_held():
            self.speech.submit(self.dictation.warm)
        return True

    def pulse(self):
        h=self.host
        if not h or not self.key:
            return
        cap=h.command_audio
        if (not cap.active or cap.state=="ERROR" or monotonic()-cap.start>15
            or h.ui.muted or h._phone_active or not h._ultimate._input_desktop_available()):
            self.abort()
            self.bar.status("Recording stopped. No command sent.")
            return
        if cap.state=="LISTENING" and self.bar.mic.text()!="Mic on":
            self.bar.mic.setText("Mic on")
            self.bar.status("Listening… Release Ctrl or Space to finish.")
        self.bar.meter.sample(cap.level)
        if monotonic()>=self.preview_at and not self.live_partial and self.enrolling is None:
            self.preview_at=monotonic()+4.
            if data:=cap.preview():
                self.live_partial=True
                self.speech.submit(self.decode,self.key,data,True)

    def _reset(self):
        self.hotkey.disarm()
        self.timer.stop()
        self.key=""
        self.bar.edit.setReadOnly(False)
        self.indicate_mic(False)
        self.bar.meter.values.clear()
        self.bar.meter.sample(0)
        if not self.continuous:
            self.kick()

    def abort(self):
        if self.host and self.key:
            self.host.command_audio.cancel()
            self.bar.edit.setText(self.draft)
            self.preview_text=""
        self._reset()

    def finish(self):
        if not self.key or not self.host:
            return
        self.hotkey.disarm()
        self.kick()
        if self.host.ui.muted or self.host._phone_active or not self.host._ultimate._input_desktop_available():
            self.abort()
            return
        take=self.host.command_audio.finish(self.key)
        self._reset()
        if self.enrolling is not None:
            self.enrol_take(take.pcm if take else b"")
            return
        if not take or not take.pcm:
            if take and take.status=="quiet" and self.preview_text:
                self.show_partial()
                return
            self.bar.edit.setText(self.draft)
            self.bar.status({
                "short":"Hold Ctrl+Space until you finish speaking.",
                "no signal":"No audio from the microphone. Check your input device and mute switch.",
                "quiet":"No clear speech. Move closer to the mic and hold Ctrl+Space while speaking.",
            }.get(take.status if take else "", "Recording interrupted. Hold Ctrl+Space and try again."))
            self.bar.edit.setFocus()
            return
        self.timings.append(("first_frame_ms",self.host.command_audio.first_ms))
        self.timings.append(("capture_ms",take.ms))
        self.bar.status("Transcribing… This can take a few seconds.")
        self.bar.edit.setReadOnly(True)
        self.speech.submit(self.decode,take.key,take.pcm,False)

    def show_partial(self):
        self.bar.edit.setText(self.preview_text)
        self.bar.edit.setReadOnly(False)
        self.bar.status("Partial transcript only. Check the words and press Enter to confirm.")
        self.bar.edit.setFocus()

    def decode(self,key,pcm,partial):
        from core import command_audio, local_dictation
        start=monotonic()
        confidence=0
        source="configured"
        text=None
        try:
            if partial:
                pcm=command_audio.clean(pcm) if self.key==key else b""
            else:
                from core.provider_policy import audio
                try:
                    text=audio("dictation",pcm,self.options["language"])
                except Exception:
                    pass  # A failed configured route can still be transcribed locally.
            if not text and pcm:
                text,confidence,source=local_dictation.decode(self.dictation,pcm,self.options["language"],partial)
        except Exception as exc:
            print("[Dictation] Transcription unavailable",type(exc).__name__)
            text=""
        text=text or ""
        if text and not partial:
            text=speech_names.spelling(text,self.names)
        elapsed=1000*(monotonic()-start)
        self.timings.append(("recognition_ms",elapsed))
        if not partial:
            print(f"[Dictation] engine={source} audio_ms={len(pcm)//32} words={len(text.split())} recognition_ms={elapsed:.0f}")
        voice="off"
        if text and not partial:
            start=monotonic()
            try:
                from core import voice_print
                voice,_=voice_print.check(pcm)
            except Exception:
                voice="off"             # a broken voice print must never cost the user their command
            self.timings.append(("voice_check_ms",1000*(monotonic()-start)))
        self.update.emit(key,"preview" if partial else ("stranger" if voice=="different" else
                         "final" if confidence>=75 else "review"),text)

    def on_update(self,key,kind,text):
        if kind=="preview":
            self.live_partial=False
            if key==self.latest and text and (self.key==key or self.bar.edit.isReadOnly()):
                self.preview_text=text
                self.bar.edit.setText(text)
            return
        if kind=="done":
            self.jobs.pop(key,None)
            self.operations.pop(key,None)
            self.history.append((key,text[:2000]))
        elif kind=="status" and key in self.operations:
            self.operations[key]=(self.operations[key][0],text)
        if key!=self.latest:
            return
        if kind in ("final","review","stranger"):
            self.bar.edit.setReadOnly(False)
            if getattr(self.host.ui,"freefall_listening",False) or key!=self.host.command_audio.key:
                self.bar.status("Recording discarded.")
                return
            if not text:
                if self.preview_text:
                    self.show_partial()
                else:
                    self.bar.edit.setText(self.draft)
                    self.bar.status("Audio received, but no words recognized. Check the speech language in Settings.")
                return
            self.bar.edit.setText(text)
            query=speech_names.podcast(text)
            if query and self.names and not any(query["name"].casefold()==row[0].casefold() for row in self.names):
                box=self.bar.spellings
                box.clear()
                box.addItem("Correct the podcast name…")
                box.addItems([row[0] for row in self.names])
                box.show()
            if kind=="stranger" and not is_emergency(text):
                self.bar.status("That didn’t sound like your enrolled voice. Press Enter to run it, or edit it.")
            elif query:
                self.bar.status("Check the podcast name. Edit it if needed, then press Enter to search.")
            elif (kind=="review" and not is_emergency(text)) or needs_review(text):
                self.bar.status("Check the transcript. Press Enter to confirm or edit it.")
            else:
                self.bar.transcript(text)
                self.submit(key,text)
        elif kind=="done":
            self.bar.result(text)
            self.bar.status("Response · "+str(len(self.jobs))+" running")
        else:
            self.bar.status(text)

    def correct_name(self,index):
        match=speech_names.podcast(self.bar.edit.text())
        if match and 1<=index<=len(self.names):
            self.bar.edit.setText(speech_names.with_name(match,self.names[index-1][0]))
            self.bar.spellings.hide()
            self.bar.edit.setFocus()
            self.bar.place()

    def enter(self):
        text=self.bar.edit.text().strip()
        if self.key:
            self.finish()
        elif text and not self.bar.edit.isReadOnly():
            self.submit(delivery.uid(),text)

    def submit(self,key,text):
        import re
        self.bar.spellings.hide()
        start=monotonic()
        h=self.host
        if not h:
            self.bar.status("Starting. Press Enter when ready.")
            return
        if re.fullmatch(r"(?:cancel(?: task)?|stop (?:this )?task)[.!?]?",text.strip(),re.I):
            self.bar.edit.clear()
            self.cancel()
            return
        if re.fullmatch(r"(?:enrol|enroll|register|learn) my voice[.!]?",text.strip(),re.I):
            self.bar.edit.clear()
            self.start_enrolment()
            return
        if re.fullmatch(r"(?:forget|delete|remove) my voice(?: print)?[.!]?",text.strip(),re.I):
            from core import voice_print
            self.bar.edit.clear()
            self.bar.result("")
            self.bar.status("Voice print deleted." if voice_print.forget() else "No voice print was saved.")
            return
        if callable(getattr(h,"local_voice_control",None)) and (answer:=h.local_voice_control(text)):
            self.stop_speech.set()
            self.bar.edit.clear()
            self.bar.result(answer)
            self.bar.status("Local voice control")
            return
        from ultimate.guidance import goal
        if target:=goal(text):
            self.bar.edit.clear()
            self.guide.begin(target)
            return
        if len(self.jobs)>=5:
            self.bar.status("Five requests are active. Cancel one or wait.")
            return
        if not h.receipts.claim(key):
            return
        self.latest=key
        self.bar.edit.clear()
        self.bar.result("")
        self.bar.status("Queued")
        stop=threading.Event()
        self.jobs[key]=stop
        speak=self.bar.speak.isChecked()
        screen=self.bar.screen.isChecked()
        if screen and self.options.get("cloud_screen"):
            from core.provider_policy import settings
            route=settings()["routes"].get("screen",{})
            if route and route.get("provider")!="local" and QMessageBox.question(self.bar,"Share this window?",
                    "Send the permitted window labels and possibly an image to "+route["provider"]+" for this question?")!=QMessageBox.StandardButton.Yes:
                self.jobs.pop(key,None)
                h.receipts.finish(key)
                self.bar.edit.setText(text)
                self.bar.status("Screen sharing cancelled.")
                return
        if screen:
            screen=(self.ambient.permissions(),self.options.get("cloud_screen",False))
        self.bar.screen.setChecked(False)
        self.operations[key]=(start,"Queued")
        self.pool.submit(self.work,key,text,speak,screen,self.origin,stop)
        self.timings.append(("submit_ms",1000*(monotonic()-start)))

    def work(self,key,text,speak,screen,origin,stop):
        h=self.host
        def progress(line):
            self.update.emit(key,"status",line)
        start=monotonic()
        result="Cancelled."
        try:
            if stop.is_set():
                return
            with delivery.scope(key,progress,stop,self.timings):
                progress("Processing…")
                from core.prime.router import classify,chosen
                with delivery.measure("agent_selection_ms"):
                    specialist=classify(text) if not screen and chosen(text) else None
                if screen:
                    from core.desktop_context import explain
                    result=explain(text,origin,*screen[0],stop,screen[1])
                elif specialist and specialist.category=="C" and len(specialist.agents)==1:
                    import asyncio
                    from core.prime.desktop import consult
                    progress("Assigned to "+specialist.agents[0].upper())
                    result=asyncio.run(consult(text,stop))
                else:
                    result=h._brain.handle(text,source="chat",speak=False)
                if stop.is_set():
                    result="Stopped. Check any action already in progress."
                elif result and speak:
                    self.stop_speech.set()
                    self.stop_speech=threading.Event()
                    h._local_stop=self.stop_speech
                    self.speech.submit(h._speak_local,result[:800],self.stop_speech,True)
        except Exception as exc:
            result="Could not finish ("+type(exc).__name__+"). Check the dashboard."
        finally:
            h.receipts.finish(key)
            self.timings.append(("task_ms",1000*(monotonic()-start)))
            self.update.emit(key,"done",result or "No result returned.")

    def start_enrolment(self):
        """Explicit voice enrolment through the bar's own capture: no second microphone owner."""
        self.enrolling=[]
        self.open()
        self.bar.result("")
        self._enrol_prompt()

    def _enrol_prompt(self,before=""):
        from core.voice_print import PHRASES
        n=len(self.enrolling)
        self.bar.status(before+"Voice enrolment "+str(n+1)+" of "+str(len(PHRASES))+": hold "+self.options["shortcut"]
                        +" and say “"+PHRASES[n]+"” Escape stops.")

    def enrol_take(self,pcm):
        from core import voice_print
        try:
            voice=voice_print.features(pcm) if pcm else None
        except Exception:
            voice=None
        if voice is None:
            self._enrol_prompt("Too short or unclear. ")
            return
        self.enrolling.append(voice)
        if len(self.enrolling)<len(voice_print.PHRASES):
            self._enrol_prompt()
            return
        takes,self.enrolling=self.enrolling,None
        try:
            voice_print.save(voice_print.build(takes))
        except (OSError,ValueError) as exc:
            self.bar.status("Could not save your voice print ("+type(exc).__name__+"). Nothing was changed.")
            return
        self.bar.status("Voice enrolled. A command in a clearly different voice will wait for Enter.")

    def cancel(self):
        started=monotonic()
        self.enrolling=None
        self.guide.stop()
        self.abort()
        stop=self.jobs.get(self.latest) or next(reversed(self.jobs.values()),None)
        if stop:
            stop.set()
        self.latest=""
        self.stop_speech.set()
        if self.host and not stop:
            self.host._request_ui_interrupt()
        self.bar.status("Stopped listening. Check any action already in progress.")
        self.timings.append(("cancel_ms",1000*(monotonic()-started)))

    def settings(self):
        self.abort()
        dlg=QDialog(self.bar if self.bar.isVisible() else None)
        dlg.setWindowTitle("JARVIS · Command settings")
        dlg.setMinimumWidth(510)
        layout=QVBoxLayout(dlg)
        tabs=QTabWidget()
        layout.addWidget(tabs)
        general=QWidget()
        tabs.addTab(general,"Commands")
        form=QFormLayout(general)
        combos={}
        form.addRow("Microphone",QLabel("Hold Ctrl+Space to talk"))
        for field,label,choices in [("language","Speech",LANGS),("reply","Reply in",REPLIES),("power","Resources",POWER)]:
            box=QComboBox()
            box.addItems(choices)
            box.setCurrentText(self.options[field])
            form.addRow(label,box)
            combos[field]=box
        info=QLabel("Tap to type. Hold Ctrl+Space to record for up to 15 seconds. Releasing either key turns off the microphone. Background listening is off.")
        info.setWordWrap(True)
        form.addRow(info)
        names=QPlainTextEdit()
        names.setFixedHeight(62)
        names.setPlainText(self.options.get("speech_names",""))
        names.setPlaceholderText("One name per line. Optional alternate spellings after |")
        names.setToolTip("Local English speech hints. Use Name | alternate spelling to correct podcast searches.")
        form.addRow("Speech names",names)
        excludes=QLineEdit(", ".join(self.options.get("excluded",[])))
        excludes.setPlaceholderText("Comma-separated names, e.g. code.exe")
        form.addRow("Exclude from Screen",excludes)
        share=QCheckBox("Ask to share Screen with my selected vision provider")
        share.setChecked(self.options.get("cloud_screen",False))
        form.addRow(share)
        from ultimate.guidance import MODES as guide_modes
        guide=QComboBox()
        guide.addItems(guide_modes)
        guide.setCurrentText(self.options.get("guide",guide_modes[0]))
        form.addRow("Notepad theme guidance",guide)
        from core import voice_print
        enrolled=voice_print.load()
        voice_row=QHBoxLayout()
        voice_state=QLabel("Enrolled "+enrolled["created"]+" from "+str(enrolled["samples"])+" recordings"
                           if enrolled else "Not enrolled")
        voice_row.addWidget(voice_state,1)
        enrol=QPushButton("Enrol my voice")
        enrol.clicked.connect(lambda:(dlg.reject(),QTimer.singleShot(0,self.start_enrolment)))
        forget=QPushButton("Forget my voice")
        forget.setEnabled(bool(enrolled))
        def drop():
            voice_print.forget()
            voice_state.setText("Not enrolled")
            forget.setEnabled(False)
        forget.clicked.connect(drop)
        voice_row.addWidget(enrol)
        voice_row.addWidget(forget)
        form.addRow("My voice",voice_row)
        voice_note=QLabel("Optional. A command in a clearly different voice waits for Enter instead of running. "
                          "Only pitch and resonance numbers are kept, no recordings. Not security: similar voices match.")
        voice_note.setWordWrap(True)
        form.addRow(voice_note)
        from ultimate.provider_settings import add as providers
        save_providers=providers(tabs,self.pool)
        from ultimate.places import add as places
        save_places=places(tabs,self.pool)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)
        if dlg.exec():
            new={**self.options,**{k:w.currentText() for k,w in combos.items()}}
            new["speech_names"]=names.toPlainText().strip()
            try:
                spellings=speech_names.vocabulary(new["speech_names"])
            except ValueError as exc:
                QMessageBox.warning(dlg,"Check speech names",str(exc))
                return
            new["guide"]=guide.currentText()
            new.update(excluded=[name.strip().casefold() for name in excludes.text().split(",") if name.strip()],
                       cloud_screen=share.isChecked())
            self.ambient.clear()
            if error:=self.hotkey.register(new["shortcut"]):
                self.register()
                QMessageBox.warning(dlg,"Shortcut conflict","Ctrl+Space is already in use. The microphone stays off.")
                return
            from core import languages
            try:
                save_places()
                save_providers()
                save_options(new)
            except ValueError as exc:
                self.register()
                QMessageBox.warning(dlg,"Check your mappings",str(exc))
                return
            except Exception as exc:
                self.register()
                QMessageBox.warning(dlg,"Save failed","Check Windows access. "+type(exc).__name__)
                return
            previous=self.options
            self.options=new
            self.names=spellings
            self.dictation.hints=speech_names.hints(spellings)
            self.resources.refresh()
            languages.configure(new["reply"])
            self.register()
            if self.host and any(new[k]!=previous[k] for k in ("mode","language","reply")):
                self.host.change_mode()

    def shutdown(self):
        self.resources.timer.stop()
        self.guide.stop()
        self.ambient.close()
        self.abort()
        self.hotkey.close()
        self.app.removeNativeEventFilter(self.hotkey)
        for event in self.jobs.values():
            event.set()
        self.stop_speech.set()
        self.pool.shutdown(wait=False,cancel_futures=True)
        self.dictation.close()
        self.speech.shutdown(wait=False,cancel_futures=True)
        self.tray.hide()


def is_emergency(text):
    import re
    return bool(re.fullmatch(r"(?:stop speaking|stop listening|mute yourself|silent mode|stay quiet|cancel(?: task)?)\W*",text,re.I))


def needs_review(text):
    """Only let clearly understood, low-risk local intents proceed directly."""
    import re
    from core.command_router import route
    from core.permissions import classify, Level
    if re.search(r"\b(send|email|delete|erase|remove|publish|post|transfer|buy|pay|order|install|close|shutdown|run|execute|type|upload|share|and then)\b",text,re.I):
        return True
    pair=re.fullmatch(r"open chrome with my ([\w .-]+) profile and find my ([\w .-]+) notes[.?!]?",text,re.I)
    if pair:
        from core.profiles import resolve
        return not bool(resolve("chrome",pair[1]))
    decision=route(text)
    if decision and decision[0]=="open_app":
        if not re.fullmatch(r"(?:open|launch|start) (?:calculator|chrome|notepad|file explorer|my [\w .-]+ (?:folder|profile)|chrome with (?:my )?[\w .-]+ profile)\W*",text,re.I):
            return True
    if decision:
        return decision[0] not in {"open_app","system_status","weather_report","search_files","get_active_window",
                                   "play_media","silent_mode","web_search"} or classify(*decision)[0]!=Level.LOW
    return not is_emergency(text)
