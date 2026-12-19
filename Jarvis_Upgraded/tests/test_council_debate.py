"""LLM Council v2 (17 Dec 2026): every keyed model sits, a debate round, tag triggers and a comparison table.
Stand-in members only: no network, keys or models."""
import random
import re
import threading

import pytest

from core import council
from core.command_router import council_match, route as route_command
from core.council import Member, run, split_debate

FRAME = re.compile(r"<<< Response ([A-Z]) · ([0-9a-f]{12}) >>>\n(.*?)\n<<< end of Response \1 · \2 >>>", re.S)


class Debater:
    """Answers, debates (adopting another answer when told to), ranks by fixed taste and chairs."""

    def __init__(self, title, answer, adopt=None, taste=(), debate_reply=None):
        self.title, self.answer, self.adopt, self.taste = title, answer, adopt, taste
        self.debate_reply = debate_reply
        self.prompts = []

    def ask(self, messages, cancel, timeout):
        prompt = messages[-1]["content"]
        self.prompts.append(prompt)
        if prompt.startswith("You are one member of a council"):
            if self.debate_reply is not None:
                return self.debate_reply, self.title.lower()
            revised = self.adopt or self.answer
            return f"CRITIQUE:\n{self.title} found a flaw.\nREVISED ANSWER:\n{revised}", self.title.lower()
        if prompt.startswith("You are judging"):
            labels = {text.strip(): label for label, _m, text in FRAME.findall(prompt)}
            order = [labels[a] for a in self.taste if a in labels]
            order += [x for x in sorted(labels.values()) if x not in order]
            return "Fine.\nFINAL RANKING:\n" + "\n".join(f"{i}. Response {x}" for i, x in enumerate(order, 1)), "m"
        if prompt.startswith("You chair"):
            return "ANSWER:\nThe council's best answer.\nDISAGREEMENTS:\n- none that matter", self.title.lower()
        return self.answer, self.title.lower()


def members(*debaters):
    return [Member(d.title, d.title, d.ask) for d in debaters]


def test_debate_revises_answers_and_reviews_the_revised_ones():
    a = Debater("Alpha", "Paris is the capital.", taste=("Paris is the capital of France.",))
    b = Debater("Beta", "Lyon is the capital.", adopt="Paris is the capital of France.",
                taste=("Paris is the capital of France.",))
    c = Debater("Gamma", "Paris is the capital of France.", taste=("Paris is the capital of France.",))
    result = run("What is the capital of France?", members(a, b, c), debate=True, rng=random.Random(1))
    assert result.debated and set(result.debate) == {"Alpha", "Beta", "Gamma"}
    assert result.revised["Beta"] == "Paris is the capital of France." and result.changed("Beta")
    assert not result.changed("Gamma")
    # Reviewers saw the revised answers, not Beta's first (wrong) answer
    review_prompts = [p for d in (a, b, c) for p in d.prompts if p.startswith("You are judging")]
    assert review_prompts and all("Lyon" not in p for p in review_prompts)
    # A member's debate prompt shows its own answer as its own and only the others as Responses
    beta_debate = next(p for p in b.prompts if p.startswith("You are one member"))
    assert "Your earlier answer:\nLyon is the capital." in beta_debate
    assert len(FRAME.findall(beta_debate)) == 2
    chair_prompt = next(p for d in (a, b, c) for p in d.prompts if p.startswith("You chair"))
    assert "debated and improved" in chair_prompt and "found a flaw" in chair_prompt
    assert result.calls == council.calls_needed(3, debate=True) == 10


def test_comparison_table_and_best_model():
    a = Debater("Alpha", "short", taste=("long and right",))
    b = Debater("Beta", "long and right", taste=("long and right",))
    result = run("Question here?", members(a, b), debate=True, rng=random.Random(2))
    text = council.format_text(result)
    assert "| Rank | Model | Average rank | Changed its answer in the debate |" in text
    assert "**Best single answer:** Beta" in text and council.winner(result) == "Beta"


def test_without_debate_the_old_council_is_unchanged():
    a, b = Debater("Alpha", "one"), Debater("Beta", "two")
    result = run("Question here?", members(a, b), rng=random.Random(3))
    assert not result.debated and not result.debate
    assert all(not p.startswith("You are one member") for d in (a, b) for p in d.prompts)
    assert result.calls == council.calls_needed(2) == 5


def test_quick_council_skips_the_debate_too():
    a, b = Debater("Alpha", "one"), Debater("Beta", "two")
    result = run("Question here?", members(a, b), quick=True, debate=True)
    assert not result.debated and result.calls == council.calls_needed(2, quick=True, debate=True) == 3


def test_a_debate_reply_without_a_revision_keeps_the_first_answer():
    a = Debater("Alpha", "first alpha", debate_reply="I think the others are wrong.")
    b = Debater("Beta", "first beta", debate_reply="garbage")
    result = run("Question here?", members(a, b), debate=True, rng=random.Random(4))
    assert result.final_answer("Alpha") == "first alpha" and not result.revised
    assert any("No member wrote a revised answer" in n for n in result.notes)


def test_split_debate():
    assert split_debate("CRITIQUE:\nB is wrong.\nREVISED ANSWER:\n**Paris.**") == ("B is wrong.", "Paris.**")
    assert split_debate("REVISED ANSWER: Paris") == ("", "Paris")
    assert split_debate("no structure") == ("no structure", "")


def test_stop_during_the_debate_ends_the_council():
    cancel = threading.Event()

    class Stopper(Debater):
        def ask(self, messages, c, timeout):
            if messages[-1]["content"].startswith("You are one member"):
                cancel.set()
            return super().ask(messages, c, timeout)
    with pytest.raises(council.CouncilError):
        run("Question here?", members(Stopper("Alpha", "a"), Stopper("Beta", "b")), debate=True, cancel=cancel)


@pytest.mark.parametrize("typed, question, quick", [
    ("#council What is the best laptop for coding?", "What is the best laptop for coding?", False),
    ("#council: is coffee bad for you?", "is coffee bad for you?", False),
    ("@council should I learn Rust or Go", "should I learn Rust or Go", False),
    ("/council compare Python and Java", "compare Python and Java", False),
    ("/llm-council explain quantum tunnelling simply", "explain quantum tunnelling simply", False),
    ("[council] best way to learn piano as an adult", "best way to learn piano as an adult", False),
    ("#quick-council is it going to rain soon?", "is it going to rain soon?", True),
    ("LLM council: which cloud is cheapest for a hobby app?", "which cloud is cheapest for a hobby app?", False),
    ("Make LLM council what is the meaning of life", "what is the meaning of life", False),
    ("make an LLM council on whether I should buy an EV", "whether I should buy an EV", False),
    ("Jarvis, make the AI council about remote work pros and cons", "remote work pros and cons", False),
    ("please start a quick llm council: is Pluto a planet?", "is Pluto a planet?", True),
    ("ask the llm council how black holes form", "how black holes form", False),
])
def test_council_triggers(typed, question, quick):
    tool, args = council_match(typed)
    assert tool == "llm_council" and args["question"] == question and bool(args.get("quick")) == quick
    assert route_command(typed) == (tool, args)


@pytest.mark.parametrize("typed", [
    "#councils are local government", "make the council tax payment", "ask the council for planning permission",
    "council-tax due date", "#council", "make llm council", "I spoke to the town council today",
])
def test_not_council(typed):
    assert council_match(typed) is None


def test_spoken_make_llm_council_uses_the_owners_words():
    assert council.spoken_question("Jarvis make LLM council what is the best phone") == "what is the best phone"
    assert council.spoken_question("LLM council should I move to Pune") == "should I move to Pune"


def test_every_keyed_provider_sits_even_outside_the_chat_order(monkeypatch):
    from core import egress, llm_router
    monkeypatch.setattr(egress, "blocks_cloud", lambda: False)
    monkeypatch.setattr(llm_router, "provider_order", lambda hard=False, need_vision=False, prefer=None: ["openai", "gemini"])
    monkeypatch.setattr(llm_router, "available", lambda: ["openai", "gemini", "deepseek", "anthropic", "nvidia", "kimi"])
    from memory import config_manager as cfg
    monkeypatch.setattr(cfg, "get_brain_priority", lambda: [])        # no custom order: provider_order is everyone
    assert [m.title for m in council.available_members(local_models=[])] == ["OpenAI", "Gemini"]
    monkeypatch.setattr(cfg, "get_brain_priority", lambda: ["openai", "gemini"])   # a custom chat order
    seats = council.available_members(local_models=[])
    assert [m.title for m in seats] == ["OpenAI", "Gemini", "DeepSeek", "Claude", "Nemotron 3 Ultra", "Kimi K3.1 Pro"]
