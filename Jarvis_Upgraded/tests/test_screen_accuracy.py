"""Target selection, display geometry, OCR and stale-point regressions. No desktop reads."""
from threading import Event
from types import SimpleNamespace as Obj
from unittest.mock import Mock
import json

import pytest
from PIL import Image

from core import app_driver, computer_observer, screen_reader as sr, screen_targets, ui_agent, vision
from tools import screen_accuracy


def text(words, x=30, y=20):
    pieces = []
    for word in words.split():
        pieces.append(sr.Word(word, x, y, x+len(word)*9, y+14))
        x += len(word)*9 + 6
    return sr.Line(words, pieces, pieces[0].l, y, pieces[-1].r, y+14)


def test_offline_target_matrix():
    for measures in screen_accuracy.targets().values():
        assert measures["total"] >= 70 and not measures["failures"]


@pytest.mark.parametrize("phrase", ["Don't Save", "Do not save", "Save As", "Always Save Documents"])
def test_ocr_word_is_not_a_button(phrase):
    assert sr.locate_checked(sr.View(lines=[text(phrase)]), "Save")[1]


def test_combined_text_button_is_counted_once():
    view = sr.View(controls=[
        sr.Control("Button", "Preview", "", 10, 25, 115, 72),
        sr.Control("Text", "Preview", "", 20, 30, 108, 62),
        sr.Control("Button", "Preview", "", 242, 25, 312, 72)])
    assert sr.locate(view, "second Preview").x == 277


def test_skill_identity_and_changed_layout(monkeypatch):
    from core.skills.runner import DesktopDriver, StepFailed, Target
    from core.skills.recorder import DesktopProbe
    c = sr.Control("Button", "New tab", "", 20, 35, 80, 70, automation_id="addTab")
    view = sr.View(hwnd=7, controls=[c])
    monkeypatch.setattr(sr, "window_controls", lambda *a, **k: view.controls)
    monkeypatch.setattr(sr, "perceive", lambda *a, **k: view)
    monkeypatch.setattr(sr, "target_current", lambda *a: True)
    driver = DesktopDriver()
    assert DesktopProbe().state({"hwnd": 7})["controls"] == [["Button", "New tab"]]
    assert driver.controls(7) == [c]
    target = Target(name="New tab", role="Button")
    assert driver.locate(7, target) == (50, 52, "uia")
    view.controls.append(sr.Control("Button", "New tab", "", 250, 32, 325, 60))
    with pytest.raises(StepFailed, match="Several"):
        driver.locate(7, target)
    target.automation_id = "addTab"
    assert driver.locate(7, target) == (50, 52, "uia-id")
    c.name = "Close tab"
    with pytest.raises(StepFailed, match="changed"):
        driver.locate(7, target)
    c.name = "New tab"
    monkeypatch.setattr(sr, "target_current", lambda *a: False)
    with pytest.raises(StepFailed, match="covered"):
        driver.locate(7, target)


def test_native_windows_click_uses_unique_control(monkeypatch):
    from actions import windows_control as wc
    window = Obj(title="Example", pid=24, hwnd=7)
    view = sr.View(hwnd=7, pid=24, title="Example", controls=[
        sr.Control("Button", "Help", "", 10, 25, 90, 65),
        sr.Control("Button", "Help", "", 182, 25, 282, 65)])
    monkeypatch.setattr(computer_observer, "get_active_window", lambda: window)
    monkeypatch.setattr(computer_observer, "activate_window", lambda hwnd: True)
    monkeypatch.setattr(sr, "perceive", lambda *a, **k: view)
    monkeypatch.setattr(sr, "target_current", lambda *a: True)
    monkeypatch.setattr(wc, "_PYAUTOGUI", True)
    fake = Mock()
    monkeypatch.setattr(wc, "pyautogui", fake, raising=False)
    assert "Paused" in wc.click_ui_element("Help", "button")
    fake.click.assert_not_called()
    assert "Clicked" in wc.click_ui_element("Help on the right", "button")
    fake.click.assert_called_once_with(232, 45)


def test_missing_window_or_unverified_result(monkeypatch):
    monkeypatch.setattr(vision, "_user_window_info", lambda: {})
    monkeypatch.setattr(vision, "_dpi_aware", lambda: None)
    with pytest.raises(RuntimeError, match="No active"):
        vision.capture("window", with_evidence=True)
    shot = vision.Shot(b"x", "image/png", 40, 20, 0, 0, 40, 20)
    for reply in ['{"achieved": "false", "evidence": "loading"}', '{"achieved": true}']:
        monkeypatch.setattr(ui_agent.router, "chat", lambda *a, **k: Obj(text=reply))
        assert not ui_agent._verify("Show Notes", shot)["achieved"]
    for point in [[1000,1000], [-1,5], [100,200,300], [None,90]]:
        with pytest.raises(ValueError):
            ui_agent._point({"point": point}, shot)


def test_adjacent_text_never_crosses_columns_or_partial_numbers():
    ln = text("Chapter 12")
    assert not sr.text_targets([ln], "Chapter 1")
    assert not sr.text_targets([ln], "Chapter")
    assert len(sr.text_targets([ln], "Chapter 12")) == 1
    ln.words[-1].l += 200
    ln.words[-1].r += 200
    assert not sr.text_targets([ln], "Chapter 12")
    assert not sr.locate(sr.View(lines=[text("Help Help")]), "Help")
    assert sr.locate(sr.View(lines=[text("Help Help")]), "second Help").x > 72


def test_negative_origin_and_conflicting_labels():
    line = text("Download", -820, -40)
    v = sr.View(left=-1000, top=-100, width=1000, height=700, lines=[line])
    assert sr.locate(v, "Download").box == (-820, -40, -748, -26)
    c = sr.Control("Button", "Upload", "", -880, -55, -715, -10)
    v.controls.append(c)
    assert sr.locate_checked(v, "Download")[1]
    c.name = "Download"
    c.enabled = False
    assert sr.locate_checked(v, "Download")[1]
    c.enabled = True
    v.controls.append(sr.Control("Text", "Download", "", -810, -41, -740, -28))
    assert sr.locate(v, "Download").box == c.rect


def test_role_and_symbol_distinctions():
    assert screen_targets.key("Print\tCtrl+P") == screen_targets.key("Print")
    for a, b in [("Zoom +", "Zoom -"), ("Version 2.3", "Version 23"), ("C++", "C")]:
        assert screen_targets.label_score(screen_targets.key(a), b) == 0
    assert screen_targets.label_score("save", "Don't Save") == 0
    assert screen_targets.label_score("export", "Export now") == 1


def test_reconcile_text_preserves_numbers_and_offsets(monkeypatch):
    from core import spell
    monkeypatch.setattr(spell, "spelled_right", lambda _: {"Count": True, "Cornnt": False, "Status": True})
    first = [text("Cornnt 931"), text("Cornnt 124", 10, 80)]
    other = [text("Count 391"), text("Count 124", 12, 81), text("Status", 160, 15)]
    lines = sr._combine_readings(first, other)
    assert {line.text for line in lines} == {"Cornnt 931", "Count 124", "Status"}
    assert next(line for line in lines if line.text == "Count 124").l == 12


def test_screen_text_omits_hidden_values():
    view = sr.View(controls=[sr.Control("Document", "Doc", "outside viewport", 0, 0, 500, 300),
                             sr.Control("Edit", "Test", "unused value", 20, 20, 60, 80),
                             sr.Control("Button", "Calendar", "", 5, 10, 80, 40)])
    assert view.text() == "Calendar"


@pytest.mark.parametrize("value", [
    {"found": "false", "point": [500, 500]}, {"found": True, "point": [501, 500], "box": [0, 0, 200, 200]},
    {"found": True, "box": [50, 50, 20, 30]}, {"found": True, "point": [0, -1]},
    {"found": True, "point": [1000, 1000]}, {"found": True, "point": [None, 90]}])
def test_visual_model_cannot_clamp_bad_coordinates_into_a_click(value, monkeypatch):
    shot = vision.Shot(b"x", "image/png", 10, 10, -100, 0, 100, 100)
    monkeypatch.setattr(vision, "_vision", lambda *a: json.dumps(value))
    assert vision.locate(shot, "Open") is None


def test_fresh_pixel_and_window_ownership(monkeypatch):
    gui = pytest.importorskip("win32gui")
    image = Image.new("RGB", (120, 60), "white")
    view = sr.View(hwnd=100, pid=23, title="Demo", left=-120, top=20, width=120, height=60, image=image)
    live = Obj(title="Demo", pid=23, rect=(-120,20,0,80), is_minimized=False, is_visible=True)
    monkeypatch.setattr(computer_observer, "_get_window_info", lambda hwnd: live)
    monkeypatch.setattr(sr, "is_locked", lambda: False)
    monkeypatch.setattr(gui, "WindowFromPoint", lambda p: 100)
    monkeypatch.setattr(gui, "IsChild", lambda *a: False)
    current = image.copy()
    monkeypatch.setattr(sr, "grab", lambda rect: (current.crop((rect[0]+120, rect[1]-20, rect[2]+120, rect[3]-20)), *rect[:2]))
    assert sr.target_current(view, -65, 55)
    current.putpixel((55, 35), (0, 0, 0))
    assert not sr.target_current(view, -65, 55)
    current.putpixel((55, 35), (255, 255, 255))
    live.pid = 32
    assert not sr.target_current(view, -65, 55)
    live.pid = 23
    monkeypatch.setattr(gui, "WindowFromPoint", lambda p: 50)
    assert not sr.target_current(view, -65, 55)


def test_duplicate_target_stops_local_and_cloud_paths(monkeypatch):
    win = Obj(hwnd=7, title="Example")
    view = sr.View(hwnd=7, title="Example", lines=[text("Options"), text("Options", y=120)])
    monkeypatch.setattr(sr, "is_locked", lambda: False)
    monkeypatch.setattr(sr, "target_window", lambda: win)
    monkeypatch.setattr(sr, "perceive", lambda *a, **kw: view)
    monkeypatch.setattr(app_driver, "front", lambda *a: True)
    click = Mock()
    monkeypatch.setattr(app_driver.inputs, "click", click)
    monkeypatch.setattr(vision, "capture", lambda *a, **kw: pytest.fail("Must not override an ambiguous result"))
    result = ui_agent.run_goal("Click Options")
    assert not result["ok"] and "more than once" in result["summary"]
    click.assert_not_called()


def test_same_frame_stale_click_stops(monkeypatch):
    shot = vision.Shot(b"x", "image/png", 20, 20, 0, 0, 20, 20, observation=sr.View())
    monkeypatch.setattr(sr, "target_current", lambda *a: False)
    click = Mock()
    monkeypatch.setattr(ui_agent.inputs, "click", click)
    with pytest.raises(ValueError):
        ui_agent._execute({"action": "click", "point": [500,500]}, shot)
    click.assert_not_called()
