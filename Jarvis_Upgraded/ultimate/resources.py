"""Bound the command workers and sampling rate. Leave external processes alone."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from PyQt6.QtCore import QTimer
import psutil

def effective(requested,battery,available,rss):
    if available < 600 or rss > 750:
        return "Eco"
    if battery and not battery.power_plugged:
        return "Eco" if requested!="Performance" else "Balanced"
    return requested


class Resources:
    def __init__(self,desk):
        self.desk=desk
        self.process=psutil.Process()
        self.samples=deque(maxlen=40)
        self.timer=QTimer(desk,interval=30000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.power=""
        self.pressure=False
        self.refresh()

    def refresh(self):
        try:
            battery=psutil.sensors_battery()
            free=psutil.virtual_memory().available/1048576
            rss=self.process.memory_info().rss/1048576
        except (psutil.Error,OSError,AttributeError):
            battery,free,rss=None,1000,0
        self.samples.append(rss)
        profile=effective(self.desk.options["power"],battery,free,rss)
        if (free<600 or rss>750) and not self.pressure:
            self.pressure=True
            if hasattr(self.desk,"ambient"):
                self.desk.ambient.toggle.setChecked(False)
                self.desk.ambient.clear()
                self.desk.tray.showMessage("Low memory","Observation paused. Save your work and review open applications.")
        elif free>900 and rss<600:
            self.pressure=False
        if profile!=self.power and not self.desk.jobs:
            old=getattr(self.desk,"pool",None)
            self.power=profile
            self.desk.pool=ThreadPoolExecutor({"Eco":2,"Balanced":3,"Performance":4}[profile],
                                               thread_name_prefix="commands")
            if old:
                old.shutdown(wait=False)
