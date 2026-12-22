"""Local recognition and transcript handling, without audio devices or API calls."""
from unittest.mock import Mock, patch
from types import SimpleNamespace

import numpy as np
import pytest

from core import command_audio, local_dictation, speech_worker
from tests.test_command_bar import make


def test_quiet_word_after_a_long_pause_survives():
    samples=np.zeros(160000,dtype="<i2")
    samples[88200:92200]=(52*np.sin(2*np.pi*190*np.arange(4000)/16000)).astype("<i2")
    cleaned=command_audio.clean(samples.tobytes())
    x=np.frombuffer(cleaned,dtype="<i2")
    assert len(x)>4000 and x.max()>600 and x.min()<-600
    assert not command_audio.clean(bytes(32000))
    assert not command_audio.clean(np.random.default_rng(22).normal(0,90,16000).astype("<i2").tobytes())


def test_zero_samples_distinguished_from_short_keypress():
    capture=command_audio.CommandCapture()
    key=capture.begin()
    capture.feed(object(),np.zeros(16000,dtype="<i2"),key)
    capture.start-=1
    assert capture.finish(key).status=="no signal"


def test_silence_does_not_trigger_a_guess_from_windows():
    engine=Mock()
    with patch("core.offline_speech.command",return_value=("open calculator",85)) as win:
        engine.recognize.return_value=("",0)
        assert local_dictation.decode(engine,bytes(32000),"English preferred",False)==("",0,"Whisper")
        win.assert_not_called()
        engine.recognize.return_value=None
        assert local_dictation.decode(engine,bytes(32000),"English preferred",False)==("open calculator",85,"Windows")
        win.assert_called_once()


def test_disagreeing_windows_result_cannot_raise_score_or_replace_words():
    engine=Mock()
    engine.recognize.return_value=("Open Chrome.",56)
    with patch("core.offline_speech.command",return_value=("open calculator",93)):
        assert local_dictation.decode(engine,bytes(32000),"English preferred",False)==("Open Chrome.",56,"Whisper")


@pytest.mark.parametrize("language",["en","hi","kn","auto"])
def test_decoder_preserves_sentences_across_pauses(language):
    parts=[SimpleNamespace(text=s,avg_logprob=-.1,no_speech_prob=.01,compression_ratio=1.)
           for s in ("First phrase.","Second phrase.")]
    model=Mock()
    model.transcribe.return_value=(iter(parts),SimpleNamespace(language="en" if language=="auto" else language))
    result=speech_worker.decode(model,bytes(32000),language,False)
    assert result["text"]=="First phrase. Second phrase."
    opts=model.transcribe.call_args.kwargs
    assert bool(opts["hotwords"])==(language=="en")
    assert opts["language"]==(None if language=="auto" else language)


def test_partial_survives_failed_final_but_never_runs():
    app,d=make()
    try:
        key=d.latest=d.key=d.host.command_audio.key="hold"
        d.bar.edit.setReadOnly(True)
        d.on_update(key,"preview","Open Chrome.")
        d.key=""
        d.on_update(key,"review","")
        assert d.bar.edit.text()=="Open Chrome." and not d.bar.edit.isReadOnly()
        assert "Partial transcript" in d.bar.info.text()
        d.on_update(key,"preview","wrong")
        assert d.bar.edit.text()=="Open Chrome."
        d.host._brain.handle.assert_not_called()
    finally:
        d.shutdown()
        d.bar.close()


def test_model_failure_falls_back_and_keeps_automatic_transcript_visible():
    app,d=make()
    try:
        d.latest=d.host.command_audio.key="hold"
        with patch("core.provider_policy.audio",side_effect=RuntimeError), \
             patch.object(d.dictation,"recognize",return_value=("Open calculator.",95)), \
             patch("core.voice_print.check",return_value=("off",0)):
            d.decode("hold",bytes(32000),False)
        d.pool.shutdown(wait=True)
        app.processEvents()
        assert "Open calculator." in d.bar.heard.text()
        assert not d.bar.edit.text()
        d.host._brain.handle.assert_called_once()
        d.dismiss()
        assert not d.bar.heard.text()
    finally:
        d.shutdown()
        d.bar.close()


def test_saved_spellings_only_correct_the_name_in_a_search():
    from core import speech_names as names
    rows=names.vocabulary("Vaibhav Sisinty | viable sysneties | viable sisinty\nExample Name")
    assert names.hints(rows)=="Vaibhav Sisinty, Example Name"
    assert names.spelling("Search for viable sysneties podcast.",rows)=="Search for Vaibhav Sisinty podcast."
    assert names.spelling("Search for Viable Sisinty's podcast",rows)=="Search for Vaibhav Sisinty podcast"
    for text in ["Search for another podcast.", "Write about viable sysneties", "Search for science podcasts",
                 "Search for viable sysneties podcast and open my files"]:
        assert names.spelling(text,rows)==text


@pytest.mark.parametrize("site,prompt",[
    ("Google","Search for Vaibhav Sisinty podcast."),
    ("YouTube","Search YouTube for Vaibhav Sisinty podcast."),
])
def test_podcast_name_reaches_site_search_verbatim(site,prompt):
    from core import command_router,ui_agent
    action,args=command_router.route(prompt)
    assert action=="ui_task" and args["app"]==site
    with patch("core.app_index.INDEX.find",return_value=[]), \
         patch("core.sites.open_site",return_value={"ok":True,"summary":"test"}) as opened:
        ui_agent.site_search(**args)
        opened.assert_called_once_with(site.casefold(),"Vaibhav Sisinty podcast")


def test_podcast_correction_is_editable_before_search():
    app,d=make()
    try:
        d.names=(("Vaibhav Sisinty",),)
        d.latest=d.host.command_audio.key="search"
        d.on_update("search","final","Search for another podcast.")
        assert not d.bar.spellings.isHidden()
        d.correct_name(1)
        assert d.bar.edit.text()=="Search for Vaibhav Sisinty podcast."
        d.host._brain.handle.assert_not_called()
        d.enter()
        d.pool.shutdown(wait=True)
        app.processEvents()
        d.host._brain.handle.assert_called_once_with("Search for Vaibhav Sisinty podcast.",source="chat",speak=False)
    finally:
        d.shutdown()
        d.bar.close()
