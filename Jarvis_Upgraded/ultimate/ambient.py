"""Opt-in observation runs in one worker, never captures ambient pixels."""
from PyQt6.QtCore import QTimer
from core import desktop_context as dc


class Ambient:
    def __init__(self,desk):
        self.desk=desk
        self.cache=dc.Cache()
        self.future=None
        self.generation=0
        self.timer=QTimer(desk)
        self.timer.timeout.connect(self.tick)
        self.toggle=desk.menu.addAction("Observe approved apps")
        self.toggle.setCheckable(True)
        self.toggle.toggled.connect(self.start)
        desk.menu.addAction("Clear desktop context",self.clear)

    def clear(self):
        self.generation+=1
        self.cache.update(None)

    def start(self,on):
        self.clear()
        self.timer.stop()
        if on:
            self.timer.start(1200)
        self.indicate()

    def indicate(self):
        label="Observing approved apps" if self.timer.isActive() else "Observation off"
        self.desk.tray.setToolTip("JARVIS · "+label+" · "+self.desk.options["shortcut"])
        self.desk.bar.screen.setText("● Screen" if self.timer.isActive() else "Screen")
        self.toggle.setText("Pause observation" if self.timer.isActive() else "Observe approved apps")

    def permissions(self):
        panel=getattr(self.desk.ui._win,"_ultimate",None)
        apps=tuple(panel.prefs.copilot_apps) if panel else ()
        return apps,tuple(self.desk.options.get("excluded",[]))

    def tick(self):
        from ultimate.command_bar import foreground
        if dc.idle():
            self.clear()
            self.timer.setInterval(5000)
            return
        hwnd=foreground()
        if self.future:
            if not self.future.done():
                return
            try:
                view=self.future.result()
                if self.token==self.generation:
                    self.cache.update(view if view and hwnd==view.hwnd else None)
            except Exception:
                self.cache.update(None)
        self.token=self.generation
        self.future=self.desk.pool.submit(dc.scan,hwnd,*self.permissions())
        interval={"Eco":7500,"Balanced":2800,"Performance":1200}[self.desk.resources.power]
        self.timer.setInterval(interval*(1+self.cache.unchanged))

    def close(self):
        self.timer.stop()
        self.clear()
