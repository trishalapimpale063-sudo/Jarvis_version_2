from unittest.mock import Mock
from core import command_router,places
from actions.open_app import open_app

def test_mapping(monkeypatch,tmp_path):
    cmd=command_router.route("Open my coding folder.")
    assert cmd==("open_app",{"app_name":"my coding folder"})
    start=Mock()
    monkeypatch.setattr(places.os,"startfile",start,raising=False)
    monkeypatch.setattr(places,"get_pref",lambda *a:{"coding":str(tmp_path)})
    assert "Explorer" in open_app(cmd[1])
    start.assert_called_once_with(str(tmp_path),"explore")
    assert "Choose" in open_app({"app_name":"my unknown folder"})
    assert start.call_count==1

def test_lesson():
    assert command_router.route("let me teach you something")==("desktop_skill",{"action":"teach_start"})

def test_index_scope(monkeypatch,tmp_path):
    from core import file_index
    from memory import config_manager
    def prefs(k,default=None):
        return {"desktop_folders":{"demo":str(tmp_path)}}.get(k,default)
    monkeypatch.setattr(config_manager,"get_pref",prefs)
    roots=file_index._roots()
    assert str(tmp_path) in roots
    from pathlib import Path
    assert not any(Path(root)==Path(root).parent for root in roots)
