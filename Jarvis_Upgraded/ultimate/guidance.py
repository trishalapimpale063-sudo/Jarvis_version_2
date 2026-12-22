"""Semantic guidance. Never send a mouse event or invoke a website or document."""
import re
from time import monotonic
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtWidgets import QLabel,QApplication,QMessageBox
from core import desktop_context as dc

MODES=("Guide me","Do it with me","Do it for me")
STEPS=(("settings","preferences"),("appearance","personalization","app theme","theme"),("dark","dark mode","dark theme"))
METHODS=("Button","TabItem","MenuItem","ListItem","TreeItem","RadioButton","CheckBox")


def goal(text):
    m=re.fullmatch(r"(?:jarvis[, ]+)?(?:show me how to (?:enable|turn on)|guide me to|show me where to click (?:for|to)|highlight)\s+(?:the )?([\w -]{1,40})[.?!]?",text.strip(),re.I)
    return m[1].strip().casefold() if m else ""


def next_control(view,target,previous=-1):
    choices=STEPS if target=="dark mode" else ((target,),)
    for step in range(len(choices)-1,previous-1,-1):
        if step<0:
            break
        found=[c for c in view.controls if c.kind in METHODS and c.label.casefold() in choices[step]]
        if found:
            return (step,found[0]) if len(found)==1 else None
    return None


def safe(view,c,target):
    return (target=="dark mode" and view.app.casefold()=="notepad.exe" and
            c.kind in ("Button","RadioButton","TabItem","ListItem") and
            c.label.casefold() in sum(STEPS,()))


class Guide:
    def __init__(self,desk):
        self.desk=desk
        self.timer=QTimer(desk,interval=220)
        self.timer.timeout.connect(self.tick)
        flags=(Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|
               Qt.WindowType.WindowDoesNotAcceptFocus|Qt.WindowType.WindowTransparentForInput)
        self.ring=QLabel("➤",None,flags)
        self.ring.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.ring.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.ring.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.ring.setStyleSheet("color:#39e7ff;font-size:23px;border:3px solid #39e7ff;border-radius:7px;background:rgba(30,185,225,28)")
        self.future=None
        desk.menu.addAction("Stop guidance",self.stop)

    def stop(self,message=""):
        self.timer.stop()
        self.ring.hide()
        if hasattr(self,"cancelled"):
            self.cancelled.set()
        if message:
            self.desk.tray.showMessage("Guidance",message)
            self.desk.bar.status(message)

    def begin(self,target):
        import threading
        self.stop()
        self.hwnd=self.desk.origin
        self.mode=self.desk.options.get("guide",MODES[0])
        self.target=target
        self.step=-1
        self.sent=set()
        self.pid=None
        self.cancelled=threading.Event()
        self.end=monotonic()+65
        self.next_scan=0
        self.desk.dismiss()
        self.last_input=dc.last_input()
        self.timer.start()

    def tick(self):
        from ultimate.command_bar import foreground
        if self.mode==MODES[2] and dc.last_input()!=self.last_input:
            self.mode=MODES[0]
            self.cancelled.set()
            self.stop("Manual input detected. Control returned to you.")
            return
        if foreground()!=self.hwnd or monotonic()>self.end:
            self.stop("Guidance stopped. The target changed or timed out.")
            return
        if self.future:
            if not self.future.done():
                return
            try:
                value=self.future.result()
            except Exception:
                value=None
            self.future=None
            if self.task is self.cancelled:
                if value is True:
                    self.next_scan=monotonic()+.5
                elif not value:
                    self.stop("I couldn’t verify this control. Continue manually.")
                    return
                else:
                    self.show(value)
                    return
        if monotonic()>=self.next_scan:
            self.task=self.cancelled
            self.future=self.desk.pool.submit(dc.scan,self.hwnd,*self.desk.ambient.permissions())

    def show(self,view):
        from ultimate.command_bar import foreground, restore
        self.next_scan=monotonic()+.55
        if self.pid and view.pid!=self.pid:
            self.stop("Window changed.")
            return
        self.pid=view.pid
        decision=next_control(view,self.target,self.step)
        if not decision:
            self.ring.hide()
            if self.step<0:
                self.stop("No unique accessible control found. Open the relevant menu and try again.")
            return
        step,c=decision
        if c.selected and (self.target!="dark mode" or step==2):
            self.stop("Verified selection of "+c.label+".")
            return
        x,y,r,b=c.rect
        screen=next((s for s in QApplication.screens() if s.name()==view.monitor),None)
        if not screen:
            self.stop("Unable to verify the target monitor.")
            return
        factor=screen.devicePixelRatio()
        rect=screen.geometry()
        self.ring.setGeometry(rect.x()+round((x-rect.x())/factor)-4,rect.y()+round((y-rect.y())/factor)-4,
                              round((r-x)/factor)+8,round((b-y)/factor)+8)
        self.ring.show()
        if step==self.step or step in self.sent:
            return
        self.step=step
        if self.mode==MODES[0] or not safe(view,c,self.target) or c.selected:
            self.desk.tray.showMessage("Step "+str(step+1),"Select "+c.label+" in "+view.app)
            return
        self.sent.add(step)
        if self.mode==MODES[1]:
            self.timer.stop()
            if QMessageBox.question(self.desk.bar,"Approve step","Select "+c.label+" in Notepad?")!=QMessageBox.StandardButton.Yes:
                self.stop()
                return
            restore(self.hwnd,int(self.desk.bar.winId()))
            self.timer.start()
        last=dc.last_input()
        stop=self.cancelled
        def invoke(current,rows):
            from core.operation_guard import exclusive
            with exclusive(True):
                if stop.is_set() or last is None or current!=view or foreground()!=view.hwnd or dc.last_input()!=last:
                    return
                matches=[el for control,el in rows if control==c]
                if len(matches)!=1 or not matches[0].is_enabled() or stop.is_set():
                    return
                if c.kind=="Button":
                    matches[0].invoke()
                else:
                    matches[0].select()
                return True
        self.task=stop
        self.future=self.desk.pool.submit(dc.scan,self.hwnd,*self.desk.ambient.permissions(),invoke)
