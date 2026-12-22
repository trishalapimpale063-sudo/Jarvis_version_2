from core import desktop_context as d
from types import SimpleNamespace as Obj

def element(name="Menu",password=False,kind="Button"):
    return Obj(element_info=Obj(name=name,control_type=kind,rectangle=Obj(left=3,top=5,right=30,bottom=40),
        element=Obj(CurrentIsPassword=password,CurrentIsOffscreen=False,CurrentHasKeyboardFocus=True)))

def test_control_privacy():
    assert d.public([element(),element(password=True)]) is None
    assert d.public([element("Payment method")]) is None
    rows=d.public([element("personal text",kind="Edit"),element("Settings")])
    assert rows[0][0].label=="" and rows[1][0].label=="Settings"

def test_duplicate_and_clear():
    c=d.Cache()
    for i in range(40):
        c.update(i+1)
    c.update(40)
    assert len(c.items)==4 and c.unchanged==1
    c.update(None)
    assert not c.items

def test_no_capture_or_model_in_blocked_window(monkeypatch):
    from PIL import ImageGrab
    monkeypatch.setattr(d,"scan",lambda *a:None)
    monkeypatch.setattr(ImageGrab,"grab",lambda **k:1/0)
    assert "sensitive" in d.explain("read screen",1,(),(),None,True)
