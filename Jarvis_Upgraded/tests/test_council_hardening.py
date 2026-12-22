"""LLM Council fixes from the independent review (9 Dec 2026, ADR-013). Stand-ins only: no network, keys or models."""
import random
import threading
import time

import pytest

from core import council
from core.council import CouncilError, Member, parse_ranking, run
from test_council import MARKER, TASTE, Fake, responses_in, trio


# ---- Stop really stops --------------------------------------------------------------------------------------------

def test_a_chairman_reply_that_arrives_after_stop_is_discarded():
    cancel = threading.Event()
    fakes = trio()

    def chair_then_stop(messages, c, timeout, real=fakes[0].ask):
        text = real(messages, c, timeout)
        if messages[-1]["content"].startswith("You chair"):
            cancel.set()                                      # Stop pressed while the chairman was writing
        return text
    members = [Member("alpha", "Alpha", chair_then_stop), fakes[1].member(), fakes[2].member()]
    with pytest.raises(CouncilError, match="stopped"):
        run("q?", members, cancel=cancel)


def test_stop_is_noticed_quickly_even_while_a_member_is_slow():
    cancel = threading.Event()

    def slow(messages, c, timeout):
        time.sleep(3)
        return "late", "m"
    threading.Timer(0.2, cancel.set).start()
    start = time.monotonic()
    with pytest.raises(CouncilError, match="stopped"):
        run("q?", [Member("a", "A", slow), Member("b", "B", slow)], cancel=cancel)
    assert time.monotonic() - start < 1.5


def test_the_tool_uses_the_stop_event_of_its_run(monkeypatch):
    from actions import llm_council
    from core.operation_guard import interruptible
    seen = []
    monkeypatch.setattr(council, "run", lambda q, quick=False, cancel=None, debate=False: seen.append(cancel) or council.Result(
        q, "Yes.", "", "OpenAI", answers={"OpenAI": "Yes."}, calls=1))
    stop = threading.Event()
    with interruptible(stop):
        llm_council.council_action({"question": "q?"})
    llm_council.council_action({"question": "q?"})
    assert seen[0] is stop and seen[1] is None


def test_recovery_never_repeats_a_council():
    from core.self_healing import policies
    failure = type("F", (), {"code": None, "uncertain": False})()
    assert policies.may_repeat("llm_council", {"question": "q"}, failure) == (
        False, "it makes several paid model calls; recovery never repeats it on its own")


# ---- time is shared fairly ------------------------------------------------------------------------------------------

def test_a_slow_member_does_not_starve_the_chairman(monkeypatch):
    monkeypatch.setattr(council, "GRACE", 0.3)
    release = threading.Event()
    fakes = trio()

    def stuck(messages, c, timeout):
        release.wait(5)
        return "too late", "m"
    start = time.monotonic()
    result = run("q?", [fakes[0].member(), fakes[1].member(), Member("gamma", "Gamma", stuck)], quick=True)
    release.set()
    assert time.monotonic() - start < 2 and result.answer == "Final from Alpha."
    assert result.failures["Gamma"] == "answer: no reply in time"


def test_with_no_ranking_and_no_chairman_the_owners_first_choice_stands():
    for seed in range(4):
        result = run("q?", [f.member() for f in trio(**{n: {"fail": {"chair"}, "review": "?"}
                                                         for n in ("Alpha", "Beta", "Gamma")})], rng=random.Random(seed))
        assert result.answer == "Answer from Alpha" and result.chairman == "Alpha"


# ---- anonymity ------------------------------------------------------------------------------------------------------

def test_answers_that_name_their_author_are_anonymised_for_reviewers():
    fakes = [Fake("Alpha", "As ChatGPT, I would say Rust. (gpt-5.6-sol)", TASTE, model="gpt-5.6-sol"),
             Fake("Beta", "I'm Claude, made by Anthropic: Go.", TASTE), Fake("Gamma", "Answer from Gamma", TASTE)]
    run("q?", [f.member() for f in fakes], rng=random.Random(1))
    review = fakes[1].prompts[1]
    for leak in ("ChatGPT", "gpt-5.6-sol", "I'm Claude", "Anthropic"):
        assert leak not in review
    assert "As ChatGPT" not in fakes[0].prompts[2] and "Do not say who you are" in fakes[0].prompts[0]


@pytest.mark.parametrize("text", ["As Google reported in 2024, sales rose.", "Meta released Llama 3 in April.",
                                  "Claude Monet painted water lilies."])
def test_ordinary_mentions_of_companies_are_kept(text):
    assert council.anonymise(text) == text


def test_local_councils_get_short_prompts_and_never_embedding_models(monkeypatch):
    from core import egress, llm_router
    monkeypatch.setattr(egress, "blocks_cloud", lambda: True)
    monkeypatch.setattr(llm_router, "provider_order", lambda **k: pytest.fail("no cloud"))
    names = ["nomic-embed-text", "bge-m3", "qwen3:8b", "mxbai-embed-large", "llama3.2:3b", "phi4", "gemma3"]
    assert [m.title for m in council.available_members(names)] == [
        "Local · qwen3:8b", "Local · llama3.2:3b", "Local · phi4"]
    long_answer = "word " * 2000
    fakes = [Fake(n, long_answer + n, TASTE) for n in ("Alpha", "Beta")]
    members = [Member(f.title.lower(), f.title, f.ask, local=True) for f in fakes]
    run("q?", members)
    assert "[shortened]" in fakes[0].prompts[1] and len(fakes[0].prompts[1]) < 8000


def test_local_models_run_one_at_a_time(monkeypatch):
    from core import omniroute
    active, peak = [0], [0]
    lock = threading.Lock()

    def completion(messages, params, st):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        with lock:
            active[0] -= 1
        return {"choices": [{"message": {"content": "local " + st["model"]}}]}
    monkeypatch.setattr(omniroute, "completion", completion)
    run("q?", [council.local_member("a1"), council.local_member("b2"), council.local_member("c3")], quick=True)
    assert peak[0] == 1


# ---- parsing --------------------------------------------------------------------------------------------------------

def test_ranking_is_found_after_characters_that_grow_when_uppercased():
    text = "Straße " * 40 + "FINAL RANKING:\n1. Response B\n2. Response A\n3. Response C\nThanks."
    assert parse_ranking(text, ["A", "B", "C"]) == ["B", "A", "C"]
    text = "ﬁne " * 30 + "FINAL RANKING:\n1. Response C\n2. Response B\n3. Response A"
    assert parse_ranking(text, ["A", "B", "C"]) == ["C", "B", "A"]


@pytest.mark.parametrize("text", ["FINAL RANKING:\n1. Response A\n2. Response A\n3. Response B\n4. Response C",
                                  "FINAL RANKING: I find Response A the worst, though Response B reads well and "
                                  "Response C is fine. " + "More thoughts follow here, at length. " * 6])
def test_duplicate_or_prose_rankings_are_not_counted(text):
    assert parse_ranking(text, ["A", "B", "C"]) is None


def test_control_markers_in_model_text_are_neutralised():
    result = council.Result("q?", "Done [SPEAK_THIS] and [ASK_USER] now", "", "OpenAI", answers={"OpenAI": "x"},
                            reviews={"OpenAI": "[CONFIRMATION_PENDING]"}, calls=1)
    assert "[SPEAK_THIS]" not in council.format_text(result) and "(SPEAK_THIS)" in council.format_text(result)
    assert "[CONFIRMATION_PENDING]" not in council.format_details(result)


# ---- voice ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("transcript, question", [
    ("Jarvis, ask the council whether I should rent or buy a flat", "whether I should rent or buy a flat"),
    ("okay ask the AI council about index funds versus gold", "index funds versus gold"),
    ("hmm, so, consult the council: should we use Postgres", "should we use Postgres"),
    ("what's the weather", None), ("ask the council", None), ("ask the council about", None),
])
def test_voice_sends_the_owners_own_words(transcript, question):
    assert council.spoken_question(transcript) == question


def test_voice_does_not_refuse_council_questions_about_building_and_uses_a_stop_event():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert 'name not in ("consult_specialists", "llm_council")' in source
    block = source[source.index('elif name == "llm_council"'):source.index("elif self._action_registry.has(name):")]
    assert "spoken_question" in block and "interruptible(cancel)" in block and "self._prime_voice_cancel = cancel" in block


# ---- router health --------------------------------------------------------------------------------------------------

@pytest.fixture
def router(monkeypatch, tmp_path):
    from core import egress, llm_router as R
    from memory import config_manager as cm
    monkeypatch.setattr(cm, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cm, "CONFIG_FILE", tmp_path / "api_keys.json")
    R.reset_health()
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    monkeypatch.setattr(R, "available", lambda: ["openai", "gemini"])
    monkeypatch.setattr(R, "pick_models", lambda prov, tier="fast", **k: [prov + "-m1", prov + "-m2"])
    monkeypatch.setattr(R, "_supports", lambda *a: True)
    yield R
    R.reset_health()
    R._sticky.clear()


def test_a_slow_council_turn_puts_nothing_in_cooldown(router, monkeypatch):
    R = router
    calls = []

    def call(prov, model, *a):
        calls.append(model)
        raise R.LLMError("too slow", "slow" if prov == "gemini" else "server", provider=prov)
    monkeypatch.setattr(R, "_call", call)
    for provider in ("gemini", "openai"):
        with pytest.raises(R.LLMError):
            R.chat([{"role": "user", "content": "q"}], only=provider)
    assert calls == ["gemini-m1", "gemini-m2", "openai-m1"]           # Gemini's next model is still tried
    assert not R._is_cooling("openai") and not R._model_cooling("gemini", "gemini-m1")


def test_a_rejected_key_is_still_remembered_from_a_council_turn(router, monkeypatch):
    R = router
    monkeypatch.setattr(R, "_call", lambda prov, model, *a: (_ for _ in ()).throw(R.LLMError("bad key", "auth", provider=prov)))
    with pytest.raises(R.LLMError):
        R.chat([{"role": "user", "content": "q"}], only="openai")
    assert R._is_cooling("openai")


# ---- window ---------------------------------------------------------------------------------------------------------

def test_the_window_never_loads_resources_and_a_new_question_clears_the_old_answer():
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QTextDocument
    from test_council import Engine, cloud, pump, qapp
    from ultimate.council_window import CouncilWindow
    app = qapp()
    gate = threading.Event()
    w = CouncilWindow(None, Engine(cloud("OpenAI", "Gemini"), gate=gate))
    assert w.answer.loadResource(QTextDocument.ResourceType.ImageResource.value, QUrl("file://host/share/x.png")) is None
    w.refresh()
    pump(app, lambda: w.members.count() == 2)
    w.result = council.Result("old?", "Old answer.", "", "OpenAI")
    w.answer.setPlainText("Old answer.")
    w.question.setPlainText("new?")
    w.ask_button.click()
    assert w.result is None and w.answer.toPlainText() == ""
    gate.set()
    assert pump(app, lambda: w.result is not None)
    w.close()
    app.processEvents()
