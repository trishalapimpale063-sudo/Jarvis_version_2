"""No real audio, keystroke injection or model requests."""
import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import numpy as np

from tests.test_command_bar import make


@pytest.mark.parametrize("released",[0x11,0x20])
def test_release_either_key_disarms_even_before_timer(monkeypatch,released):
    app,d=make()
    hot=d.hotkey
    pressed={0x11,0x20}
    try:
        hot.close()
        monkeypatch.setattr(hot,"_user",SimpleNamespace(
            GetAsyncKeyState=lambda k:0x8000 if k in pressed else 0,
            UnregisterHotKey=Mock()))
        hot.registered=True
        hot.keys=(0x20,0x11)
        hot._pressed()
        assert hot.pending and not d.host.command_audio.active
        pressed.remove(released)
        hot._check()
        assert not d.key and not hot.timer.isActive()
        for _ in range(3):
            pressed.add(released)
            hot._pressed()
            hot.deadline=0
            hot._check()
            assert d.microphone_held() and d.host.command_audio.active
            pressed.remove(released)
            assert not d.microphone_held()
            pressed.add(released)
            assert not d.microphone_held()
            hot._check()
            assert not d.host.command_audio.active and not d.key
            assert d.bar.mic.text()=="Mic off"
        d.host._brain.handle.assert_not_called()
    finally:
        d.shutdown()
        d.bar.close()


def test_passive_device_list_never_opens_a_microphone(monkeypatch):
    from core import audio_devices as a
    import sounddevice as sd
    opened=Mock()
    monkeypatch.setattr(a,"_passive_input",True)
    monkeypatch.setattr(a,"_chosen_api",{"input":None,"output":None})
    monkeypatch.setattr(sd,"InputStream",opened)
    monkeypatch.setattr(sd,"query_devices",lambda:[dict(name="Demo Mic",hostapi=0,
                          max_input_channels=1,max_output_channels=0)])
    monkeypatch.setattr(sd,"query_hostapis",lambda:[dict(name="Windows DirectSound")])
    assert "Demo Mic" in a._query()["input"]
    assert not a._usable(0,"input")
    assert not a._transport_works(0,"input",("x","input"))
    opened.assert_not_called()


@pytest.mark.parametrize("early",[True,False])
def test_release_cuts_off_stream_during_open_or_before_ui_reacts(monkeypatch,early):
    import main
    from core.command_audio import CommandCapture
    async def run():
        held=threading.Event()
        held.set()
        cap=CommandCapture()
        key=cap.begin()
        host=SimpleNamespace(desk=SimpleNamespace(continuous=False,microphone_held=held.is_set),
            ui=SimpleNamespace(muted=False,write_log=Mock()),_mic_restart_event=asyncio.Event(),
            command_audio=cap,_phone_active=False,out_queue=asyncio.Queue(),_is_speaking=False,
            _greeting_in_progress=False,_speaking_lock=threading.Lock(),_playback_end_time=0,
            _diag_log=Mock(),_pipeline_stage=Mock(),_pipe_cb_errors=0)
        stream=Mock(device=1,active=True)
        opening=threading.Event()
        proceed=threading.Event()
        def resolve(name):
            opening.set()
            proceed.wait(2)
            return 1
        mic=Mock(return_value=stream)
        monkeypatch.setattr(main.audio_devices,"command_input",resolve)
        monkeypatch.setattr(main.sd,"InputStream",mic)
        monkeypatch.setattr(main,"get_input_device",lambda:"Demo")
        task=asyncio.create_task(main.JarvisLive._run_mic_pipeline(host))
        try:
            assert await asyncio.to_thread(opening.wait,2)
            if early:
                held.clear()
                proceed.set()
                await asyncio.sleep(.08)
                mic.assert_not_called()
            else:
                proceed.set()
                for _ in range(100):
                    if stream.start.called:
                        break
                    await asyncio.sleep(.005)
                stream.start.assert_called_once()
                frame=np.ones((512,1),dtype=np.int16)
                cb=mic.call_args.kwargs["callback"]
                cb(frame,512,None,None)
                assert host._pipe_cb_count==1
                held.clear()
                cb(frame,512,None,None)
                assert host._pipe_cb_count==1
                await asyncio.sleep(.1)
                stream.abort.assert_called_once()
                stream.close.assert_called_once()
                assert mic.call_count==1 and cap.key==key
            assert not task.done()
        finally:
            proceed.set()
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    asyncio.run(run())
