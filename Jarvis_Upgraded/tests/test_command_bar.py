import time
from types import SimpleNamespace
from unittest.mock import Mock
from PyQt6.QtWidgets import QApplication,QMainWindow
from PyQt6.QtCore import QRect,pyqtSignal
from core.command_audio import CommandCapture
from core.delivery import Receipts
from ultimate.command_bar import Desktop,DEFAULT,location,needs_review

class Window(QMainWindow):
    _confirm_sig=pyqtSignal(str,str)

def make():
    app=QApplication.instance() or QApplication([])
    win=Window()
    ui=SimpleNamespace(_win=win,muted=False)
    desk=Desktop(ui,DEFAULT.copy())
    brain=Mock()
    brain.handle.return_value="Done"
    desk.attach(SimpleNamespace(ui=ui,_loop=None,_is_speaking=False,_phone_active=False,receipts=Receipts(),
        _ultimate=SimpleNamespace(_input_desktop_available=lambda:True),command_audio=CommandCapture(),
        _request_ui_interrupt=Mock(),_brain=brain))
    return app,desk

def test_tap_repeat_escape_and_single_delivery():
    app,d=make()
    try:
        for _ in range(100):
            assert d.begin() and not d.begin()
            d.finish()
            d.finish()
            assert not d.bar.edit.isReadOnly()
            d.dismiss()
        d.host._brain.handle.assert_not_called()
        d.submit("same","open calculator")
        d.submit("same","open calculator")
        d.pool.shutdown(wait=True)
        app.processEvents()
        d.host._brain.handle.assert_called_once_with("open calculator",source="chat",speak=False)
        assert not d.bar.speak.isChecked()
        d.cancel()
        d.host._request_ui_interrupt.assert_called()
    finally:
        d.shutdown()
        d.bar.close()

def test_placement_and_confirmation():
    for x,scale in [(0,1),(-1920,1.25),(1920,2)]:
        rect=QRect(x,0,int(1920/scale),int(1020/scale))
        left,top=location(rect,632,144)
        assert rect.contains(left,top) and rect.contains(left+631,top+143)
    assert needs_review("send the email")
    assert not needs_review("open calculator")


def test_tray_restores_dashboard_without_starting_capture():
    from PyQt6.QtWidgets import QSystemTrayIcon
    app,d=make()
    win=d.ui._win
    try:
        for reason in (QSystemTrayIcon.ActivationReason.Trigger,
                       QSystemTrayIcon.ActivationReason.DoubleClick):
            win.showMinimized()
            app.processEvents()
            d.tray.activated.emit(reason)
            app.processEvents()
            assert win.isVisible() and not win.isMinimized()
            assert not d.bar.isVisible() and not d.host.command_audio.active
        d.hotkey.tap()
        assert d.bar.isVisible() and not d.host.command_audio.active
    finally:
        d.shutdown()
        d.bar.close()
        win.close()


def test_launch_visibility_is_independent_of_push_to_talk(monkeypatch):
    import main
    from core import diag_log, egress, omniroute, single_instance
    from ultimate import command_bar
    monkeypatch.setattr(single_instance,"acquire",lambda:True)
    for module in (diag_log,egress,omniroute):
        monkeypatch.setattr(module,"install",Mock())
    monkeypatch.setattr(main.audio_devices,"configure",Mock())
    monkeypatch.setattr(command_bar,"load_options",lambda:DEFAULT.copy())
    class ReachedDashboard(Exception):
        pass
    for flags,hidden in (([],False),(["--background"],True)):
        monkeypatch.setattr(main.sys,"argv",["main.py",*flags])
        ui=Mock(side_effect=ReachedDashboard)
        monkeypatch.setattr(main,"JarvisUI",ui)
        try:
            main.main()
        except ReachedDashboard:
            pass
        ui.assert_called_once_with("face.png",background=hidden)

def test_language_preferences_and_controls():
    from core import languages
    from main import JarvisLive
    from core import silent
    h=SimpleNamespace(_asst_name="Ultron",_local_stop=Mock(),_drain_speaker=Mock(),_mute_by_voice=Mock())
    languages.configure("Follow my spoken language")
    try:
        assert "English for this turn" in languages.instruction("नमस्ते")
        assert languages.codes("Kannada preferred")[0]=="kn-IN"
        assert "Hindi for this turn" in languages.instruction("क्या आप मुझे समझा सकते हैं")
        for phrase in ("stay quiet","stop speaking","silent mode"):
            assert JarvisLive.local_voice_control(h,phrase) and silent.active()
        for phrase in ("mute yourself","stop listening"):
            JarvisLive.local_voice_control(h,phrase)
        assert h._mute_by_voice.call_count==2
    finally:
        languages.configure("")
        silent.set_silent(False,"test")
