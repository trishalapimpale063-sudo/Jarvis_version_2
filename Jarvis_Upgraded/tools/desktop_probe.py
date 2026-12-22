"""Isolated UI tests. --speech uses synthesized audio and the installed local decoder."""
import os,sys,time,statistics,json,threading,asyncio
from pathlib import Path
from collections import defaultdict
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
os.environ.update(QT_QPA_PLATFORM="offscreen",JARVIS_DISABLE_ROUTINES="1",JARVIS_DISABLE_INDEXING="1")
if "--native" in sys.argv:
    os.environ["QT_QPA_PLATFORM"]="windows"
from tools.run_tests import prepare_workspace
import psutil
report=Path(sys.argv[1]).absolute()
workspace=prepare_workspace()
os.environ["JARVIS_VAULT_DIR"]=str(workspace/"config"/"vault")
clock=time.perf_counter
start=clock()
import main
if "--speech" in sys.argv:
    from core import local_dictation
    local_dictation.PYTHON=root/"models"/"speech-runtime"/"Scripts"/"python.exe"
    local_dictation.MODEL=root/"models"/"whisper-small"
from core import egress
egress.set_mode("local_only",persist=False)
egress.install()
from ultimate.command_bar import Desktop,DEFAULT
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication,QDialog
from unittest.mock import Mock
from ctypes import wintypes
import ctypes

def stats(values):
    return {"n":len(values),"median":round(statistics.median(values),3),"p95":round(sorted(values)[int(.95*(len(values)-1))],3)}

ui=main.JarvisUI("face.png",background=True)
options=DEFAULT.copy()
if "--podcast" in sys.argv:
    options["speech_names"]="Vaibhav Sisinty | viable sysneties | viable Sisinty | Vaibhav sysneties"
desk=Desktop(ui,options)
ui.desk=desk
ui._win._desktop=desk
app=QApplication.instance()
host=main.JarvisLive(ui)
desk.attach(host)
opened=[]
main.sd.InputStream=lambda *a,**k:opened.append(1)
if "--speech" in sys.argv:
    class Stream:
        active=False
        device="fixture"
        def __init__(self,**kwargs):
            self.callback=kwargs["callback"]
            opened.append(self)
        def start(self):
            self.active=True
        def stop(self):
            self.active=False
        def close(self):
            self.active=False
    main.sd.InputStream=Stream
    main.audio_devices.command_input=lambda name:1
    host._brain.bus.run=Mock(return_value="Dry run")
    host._brain.speak_cb=Mock()
def run():
    asyncio.run(host.run())
threading.Thread(target=run,daemon=True).start()
def pump(seconds):
    end=clock()+seconds
    while clock()<end:
        app.processEvents()
        time.sleep(.01)
pump(.35)
proc=psutil.Process()
result={"startup_with_350ms_event_pump_ms":round((clock()-start)*1000),
    "registered":desk.hotkey.registered,"dashboard_hidden":not ui._win.isVisible(),
    "host_bound":desk.host is host,"standby":host.session is None}
print("boot",result,flush=True)
if "--speech" in sys.argv:
    import numpy as np,win32com.client as com
    from core import profiles
    profiles.settings=lambda name:{"aliases":{"college":"Default"}}
    profiles.labels=lambda name:[("Default","Sample")]
    voice=com.Dispatch("SAPI.SpVoice")
    phrases=[("short","Open calculator."),("compound","Open Chrome with my college profile and find my physics notes.")]
    if "--podcast" in sys.argv:
        phrases=[("name","Search for Vaibhav Sisinty podcast."),("variant","Search for viable sysneties podcast.")]
    for case,phrase in phrases:
        stream=com.Dispatch("SAPI.SpMemoryStream")
        fmt=com.Dispatch("SAPI.SpAudioFormat")
        fmt.Type=18
        stream.Format=fmt
        voice.AudioOutputStream=stream
        voice.Speak(phrase,16)
        data=np.frombuffer(bytes(stream.GetData()),dtype="<i2").reshape(-1,1)
        count=len(opened)
        held=True
        desk.hotkey._held=lambda:held
        desk.hotkey._pressed()
        pump(.17)
        result[case+"_began"]=bool(desk.key)
        end=clock()+4
        while (len(opened)==count or not opened[-1].active) and clock()<end:
            pump(.01)
        if len(opened)==count:
            print("blocked",desk.bar.info.text(),flush=True)
            break
        source=opened[-1]
        start=clock()
        for i in range(0,len(data),512):
            source.callback(data[i:i+512],512,None,None)
            while clock()<start+(i+512)/16000:
                app.processEvents()
                time.sleep(.002)
        result[case+"_ready"]=desk.bar.mic.text()=="Mic on"
        held=False
        pump(.07)
        result[case+"_off"]=not source.active and not desk.key and ui.muted and desk.bar.mic.text()=="Mic off"
        assert result[case+"_off"], "Capture survived release"
        desk.finish()  # duplicate release must not submit again
        end=clock()+25
        while (desk.bar.edit.isReadOnly() or desk.jobs) and clock()<end:
            pump(.01)
        result[case+"_status"]=desk.bar.info.text()
        result[case+"_draft"]=desk.bar.edit.text()
        result[case+"_heard"]=desk.bar.heard.text()
        result[case+"_streams"]=len(opened)-count
        if "--podcast" in sys.argv:
            assert result[case+"_draft"].rstrip(".").casefold()=="search for vaibhav sisinty podcast"
            assert host._brain.bus.run.call_count==(0 if case=="name" else 1)
            desk.enter()
            end=clock()+5
            while desk.jobs and clock()<end:
                pump(.01)
            assert host._brain.bus.run.call_args.args[:2]==("ui_task",{
                "goal":"search for 'Vaibhav Sisinty podcast'","app":"Google"})
        desk.dismiss()
        pump(.15)
    result["calls"]=[(x.args[0],x.args[1]) for x in host._brain.bus.run.call_args_list]
    result["spoken"]=host._brain.speak_cb.call_count
    result["metrics"]=list(desk.timings)
    report.write_text(json.dumps(result,indent=2),encoding="utf8")
    print(result,flush=True)
    desk.shutdown()
    os._exit(0)
if "--native" in sys.argv:
    if desk.hotkey.registered:
        desk.hotkey._held=lambda:False
        ctypes.windll.user32.PostMessageW(wintypes.HWND(desk.hotkey.hwnd),0x0312,desk.hotkey.hotkey_id,0)
        pump(.10)
        result["tap_visible"]=desk.bar.isVisible()
        result["tap_focus"]=desk.bar.edit.hasFocus()
        result["dispatched"]=len(desk.jobs)
        desk.dismiss()
result["cpu_count"]=psutil.cpu_count()
proc.cpu_percent(None)
samples=[]
for _ in range(45 if "--native" in sys.argv else 12):
    pump(1)
    samples.append([proc.cpu_percent(None)/psutil.cpu_count(),proc.memory_info().rss/1048576,proc.num_threads(),len(proc.children())])
result["idle"]=[stats(v) for v in zip(*samples)]
result["idle_input_calls"]=len(opened)
if "--native" in sys.argv:
    report.write_text(json.dumps(result,indent=2),encoding="utf8")
    desk.shutdown()
    os._exit(0)
def close_dialog():
    active=app.activeModalWidget()
    if isinstance(active,QDialog):
        result["settings"]=True
        active.reject()
QTimer.singleShot(100,close_dialog)
desk.settings()
latency=[]
for i in range(100):
    t=clock()
    desk.open()
    app.processEvents()
    latency.append((clock()-t)*1000)
    if i%2==0:
        desk.cancel()
    desk.dismiss()
    app.processEvents()
result["first_offscreen_ms"]=round(latency[0],3)
result["warm_offscreen_ms"]=stats(latency[1:])
desk.open()
host._brain.speak_cb=Mock()
host._brain.bus.run=Mock(return_value="Dry run")
def submit(i,text):
    desk.submit("fixture"+str(i),text)
    end=clock()+5
    while desk.jobs and clock()<end:
        app.processEvents()
        time.sleep(.002)
    if desk.jobs:
        raise RuntimeError("bar timed out")
for i in range(15):
    submit(i,"open calculator")
    submit(i,"open calculator")
result["dispatch_count"]=host._brain.bus.run.call_count
result["speak_count"]=host._brain.speak_cb.call_count
submit("compound","Open Chrome with my college profile and find my physics notes.")
result["compound"]=[r.args[0] for r in host._brain.bus.run.call_args_list[15:]]
result["last_reply"]=desk.history[-1][1][:180]
buckets=defaultdict(list)
for name,ms in desk.timings:
    buckets[name].append(ms)
result["metrics"]={k:stats(v) for k,v in buckets.items()}
result["rss_after"]=round(proc.memory_info().rss/1048576,2)
report.write_text(json.dumps(result,indent=2),encoding="utf8")
desk.shutdown()
print(result,flush=True)
os._exit(0)
