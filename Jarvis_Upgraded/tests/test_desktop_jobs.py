from unittest.mock import Mock
import threading
from tests.test_command_bar import make

def test_jobs_independent(monkeypatch):
    from core.prime import desktop,projects
    host=Mock()
    host.list.return_value=[]
    monkeypatch.setattr(projects,"projects",lambda:host)
    ready=threading.Barrier(3)
    release=threading.Event()
    async def consult(text,stop):
        ready.wait(6)
        release.wait(6)
        return text+" result"
    monkeypatch.setattr(desktop,"consult",consult)
    app,d=make()
    try:
        for name in ["atlas","athena"]:
            d.submit(name,"ask "+name+" about studying")
        ready.wait(6)
        app.processEvents()
        d.tasks()
        assert d.manager.rows.count()==2
        d.manager.rows.setCurrentRow(0)
        d.manager.cancel()
        assert d.jobs["atlas"].is_set() and not d.jobs["athena"].is_set()
        release.set()
        d.pool.shutdown(wait=True)
        app.processEvents()
        assert "Stopped" in dict(d.history)["atlas"]
        assert "athena" in dict(d.history)["athena"]
    finally:
        release.set()
        if d.manager:
            d.manager.close()
        d.shutdown()
        d.bar.close()
