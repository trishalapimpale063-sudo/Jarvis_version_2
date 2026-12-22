import threading
import numpy as np
from core import delivery,brain
from core.command_audio import CommandCapture

def test_aborted_request_waiting_for_brain():
    job=threading.Event()
    b=brain.Brain()
    result=[]
    def work():
        with delivery.scope(stop=job):
            result.append(b.handle("open calculator",speak=False))
    with b._lock:
        t=threading.Thread(target=work)
        t.start()
        job.set()
    t.join(10)
    assert result==["Cancelled before execution."]

def test_old_stream_during_new_take():
    c=CommandCapture()
    first=c.begin()
    c.cancel()
    second=c.begin()
    c.feed(object(),np.ones(16000,dtype="int16"),first)
    assert not c.preview()
    c.feed(object(),np.ones(16000,dtype="int16"),second)
    assert c.preview()

def test_relative_reminder_time_first():
    from core.command_router import route
    tool,args=route("remind me in 10 minutes to study")
    assert tool=="reminder" and args["message"]=="study"

def test_uncertain_does_not_dispatch():
    from tests.test_command_bar import make
    app,d=make()
    try:
        d.latest=d.host.command_audio.key="draft"
        d.on_update("draft","review","open calculator")
        assert d.bar.edit.text()=="open calculator"
        d.host._brain.handle.assert_not_called()
    finally:
        d.shutdown()
        d.bar.close()
