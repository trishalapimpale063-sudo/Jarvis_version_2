import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import Mock
from ultimate.resources import effective

def test_profile():
    assert effective("Performance",None,1300,100)=="Performance"
    assert effective("Balanced",Obj(power_plugged=False),2000,250)=="Eco"
    assert effective("Performance",None,100,600)=="Eco"

def test_no_idle_input_or_voice(monkeypatch):
    import main
    async def run():
        host=Obj(desk=Obj(continuous=False),ui=Obj(muted=False,set_state=Mock()),
             _mic_restart_event=asyncio.Event(),_mode_event=asyncio.Event(),
             _set_conn_ui=Mock(),_wake_detector=None,command_audio=Obj(active=False))
        meter=Mock()
        monkeypatch.setattr(main,"_OutputMeter",meter)
        tasks=[asyncio.create_task(fn(host)) for fn in
               [main.JarvisLive._voice_modes,main.JarvisLive._run_mic_pipeline]]
        await asyncio.sleep(.02)
        assert all(not t.done() for t in tasks),[t.exception() for t in tasks if t.done()]
        meter.assert_not_called()
        host.ui.set_state.assert_called_once_with("IDLE")
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
    asyncio.run(run())
