from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
import pytest,requests
from core import provider_policy as p, llm_router as ll, offline, egress

@pytest.fixture
def policy(monkeypatch,tmp_path):
    cfg={**p.DEFAULTS,"routes":{}}
    monkeypatch.setattr(p,"settings",lambda:cfg)
    monkeypatch.setattr(p,"DB",tmp_path/"usage.db")
    monkeypatch.setattr(offline,"disconnected",lambda:False)
    monkeypatch.setattr(egress,"blocks_cloud",lambda:False)
    monkeypatch.setattr(p.cfg,"get_api_key",lambda x:"test-key")
    return cfg

def test_cap_limit(policy):
    policy["limit"]=3
    def attempt(i):
        try:
            p.quota("openai")
            return 1
        except RuntimeError:
            return 0
    with ThreadPoolExecutor(5) as ex:
        assert sum(ex.map(attempt,range(15)))==3
    assert p.quota()==3
    assert p.quota("local")==0

def test_restrict(policy,monkeypatch):
    policy["routes"]["chat"]=dict(provider="openai",model="selected")
    monkeypatch.setattr(ll,"chat_order",lambda *a:["gemini","openai"])
    monkeypatch.setattr(ll,"pick_models",lambda *a:["other"])
    call=Mock(return_value=ll.LLMResult(text="reply"))
    monkeypatch.setattr(ll,"_call",call)
    assert ll.chat([]).text=="reply"
    assert call.call_args.args[:2]==("openai","selected")
    assert p.quota()==1
    policy["limit"]=1
    with pytest.raises(ll.LLMError):
        ll.chat([])
    assert call.call_count==1

def test_catalog_speech(policy,monkeypatch):
    req=Mock(status_code=200)
    req.json.return_value={"data":[{"id":"transcribe-test"},{"id":"tts-test"}]}
    monkeypatch.setattr(requests,"get",Mock(return_value=req))
    assert p.catalog("openai")=={"transcribe-test":{"dictation"},"tts-test":{"synthesis"}}
    post=Mock(return_value=req)
    monkeypatch.setattr(requests,"post",post)
    assert p.audio("dictation",b"")==None
    post.assert_not_called()
    policy["routes"]["dictation"]=dict(provider="openai",model="transcribe-test")
    req.json.return_value={"text":"hello"}
    assert p.audio("dictation",bytes(32000))=="hello"
    assert post.call_args.kwargs["files"]["file"][1][:4]==b"RIFF"
    req.status_code=401
    with pytest.raises(ValueError,match="401"):
        p.catalog("openai")
    monkeypatch.setattr(egress,"blocks_cloud",lambda:True)
    assert p.audio("dictation",b"")==None
    assert post.call_count==1

def test_gemini_transcription_is_explicit_and_uses_no_tools(policy,monkeypatch):
    policy["routes"]["dictation"]={"provider":"gemini","model":"gemini-test"}
    response=Mock(status_code=200)
    response.json.return_value={"candidates":[{"content":{"parts":[{"text":"ನಮಸ್ಕಾರ"}]}}]}
    post=Mock(return_value=response)
    monkeypatch.setattr(requests,"post",post)
    assert p.audio("dictation",bytes(6000),"Kannada preferred")=="ನಮಸ್ಕಾರ"
    assert set(post.call_args.kwargs["json"])=={"contents"}
    assert "Kannada preferred" in post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
    assert p.quota()==1
