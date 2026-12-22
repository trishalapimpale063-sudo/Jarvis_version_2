from ultimate.guidance import next_control,goal,safe
from core.desktop_context import Control,Snapshot

def test_dark_steps_and_boundaries():
    assert goal("Jarvis, show me how to enable dark mode.")=="dark mode"
    def screen(*labels,app="Notepad.exe"):
        return Snapshot(1,3,"example",app,"display",tuple(Control(x,"Button",(2,2,4,4)) for x in labels))
    assert next_control(screen("Settings","Settings"),"dark mode") is None
    for step,name in enumerate(("Settings","Appearance","Dark")):
        view=screen(name)
        n,c=next_control(view,"dark mode")
        assert n==step and safe(view,c,"dark mode")
        assert not safe(screen(name,app="chrome.exe"),c,"dark mode")
    assert not next_control(screen("Settings"),"dark mode",2)
    assert not safe(screen("Delete"),Control("Delete","Button",()),"dark mode")
    assert not goal("click send")
