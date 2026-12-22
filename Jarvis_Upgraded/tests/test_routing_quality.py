"""Specialist routing quality (9 Dec 2026, ADR-011). The scores come from tests/fixtures/routing/ and tools/routing_eval.py; no model,
network or key is used."""
import asyncio
import importlib.util
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.prime.router import classify

ROOT = Path(__file__).resolve().parents[1]


def evaluator():
    spec = importlib.util.spec_from_file_location("routing_eval", ROOT / "tools" / "routing_eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_routing_scores_do_not_fall_below_the_recorded_ones():
    tool = evaluator()
    dev, holdout = tool.score(tool.cases("dev")), tool.score(tool.cases("holdout"))
    assert dev["cases"] == 120 and holdout["cases"] == 110
    assert dev["passed"] >= 64 and holdout["passed"] >= 58, (dev["misses"], holdout["misses"])
    # ordinary conversation must never be handed to a specialist
    assert dev["false_specialist"] == 0 and holdout["false_specialist"] == 0, (dev["misses"], holdout["misses"])


@pytest.mark.parametrize("text", [
    "I need permission from my manager to work from home on Friday",
    "what's the best way to respect my roommate's privacy",
    "What can I derive from the ending of that movie?",
    "my morning workflow is chaos lol, any quick motivation?",
    "Don't create the user interface yet, I'm still thinking",
])
def test_everyday_words_do_not_pick_a_specialist(text):
    route = classify(text)
    assert route.agents == () and route.category == "A", route


@pytest.mark.parametrize("text, agent", [
    ("Review application authentication", "sentinel"),
    ("Check the permissions in my app", "sentinel"),
    ("Please review our privacy policy for gaps", "sentinel"),
    ("Derive the kinetic energy formula", "athena"),
    ("Explain the derivation of the quadratic formula", "athena"),
    ("Plan the workflow for our product launch", "chronos"),
    ("Jarvis, explain hyperconjugation.", "athena"),
])
def test_specialist_requests_still_route(text, agent):
    assert agent in classify(text).agents


class Host:
    """Stands in for the coordinator: every specialist answers with the given status and error codes."""

    def __init__(self, status, codes=(), confirm=False, task_errors=(), empty=False):
        self.status, self.codes, self.confirm, self.task_errors, self.empty = status, codes, confirm, task_errors, empty
        self.registry = SimpleNamespace(state=lambda name: "READY", local_models={})
        self.runs = 0

    async def run(self, route, **kwargs):
        self.runs += 1
        results = [] if self.empty else [
            {"agent_id": a, "status": self.status, "requires_confirmation": self.confirm,
             "errors": [{"code": c, "message": c} for c in self.codes]} for a in route.agents]
        return {"status": self.status, "results": results,
                "errors": [{"code": c, "message": c} for c in self.task_errors]}


@pytest.fixture
def consult(monkeypatch):
    from core import quick_answers
    from core.prime import desktop
    monkeypatch.setattr(quick_answers, "direct_study_answer", lambda text: None)
    monkeypatch.setattr(desktop, "answer", lambda task: "SPECIALIST REPLY")

    def call(text, status, cancel=None, host_args=None, **kwargs):
        host = Host(status, **(host_args or {}))
        return asyncio.run(desktop.consult(text, cancel or threading.Event(), host=host, **kwargs)), host
    return call


@pytest.mark.parametrize("status, codes", [
    ("blocked", ("permission_denied",)),            # FORGE / SENTINEL without a file grant
    ("needs_clarification", ("missing_topic",)),    # ATHENA
    ("needs_clarification", ("out_of_scope",)),     # QUANTUM without a dataset
    ("partial", ()),                                 # ORACLE offline: "Insufficient evidence"
    ("partial", ("scope_incomplete",)),             # ATLAS
])
def test_an_automatic_pick_that_cannot_answer_hands_back_to_jarvis(consult, status, codes):
    reply, host = consult("Explain photosynthesis", status, host_args={"codes": codes})
    assert host.runs == 1 and reply is None


@pytest.mark.parametrize("status, host_args", [
    ("blocked", {"codes": ("sensitive_input",)}),                     # card numbers, passwords
    ("blocked", {"codes": ("deceptive_practice",)}),                  # TITAN declines deceptive plans
    ("blocked", {"codes": ("permission_denied", "sensitive_input")}),
    ("blocked", {"codes": ("some_new_code",)}),                       # unknown codes are never hidden
    ("blocked", {"confirm": True}),                                   # out-of-authority action awaiting a yes
    ("needs_clarification", {"codes": ("missing_topic",), "confirm": True}),
    ("blocked", {}),                                                  # a refusal that gives no reason
    ("failed", {}),
    ("failed", {"task_errors": ("incompatible",), "empty": True}),    # tampered package: integrity stop
    ("failed", {"empty": True}),                                      # no result at all is never hidden
    ("partial", {"task_errors": ("incompatible",)}),
])
def test_refusals_integrity_stops_and_confirmations_are_never_handed_back(consult, status, host_args):
    reply, host = consult("Work out compound interest on my savings", status, host_args=host_args)
    assert host.runs == 1 and reply == "SPECIALIST REPLY"


def test_a_cancelled_request_is_not_handed_back(consult):
    cancel = threading.Event()
    cancel.set()
    reply, _ = consult("Explain photosynthesis", "needs_clarification", cancel=cancel,
                       host_args={"codes": ("missing_topic",)})
    assert reply == "SPECIALIST REPLY"
    reply, _ = consult("Explain photosynthesis", "cancelled", host_args={"codes": ("missing_topic",)})
    assert reply == "SPECIALIST REPLY"


def test_an_automatic_pick_that_answers_is_shown(consult):
    reply, host = consult("Explain photosynthesis", "completed")
    assert host.runs == 1 and reply == "SPECIALIST REPLY"


@pytest.mark.parametrize("text, kwargs", [
    ("ask athena: explain photosynthesis", {}),
    ("@forge why is my loop infinite", {}),
    ("Jarvis, ask athena: explain photosynthesis.", {}),           # voice transcripts start with the wake word
    ("Hey Jarvis, @forge why is my loop infinite?", {}),
    ("OK Jarvis: talk to oracle about battery recycling", {}),
    ("run a statistical analysis on my survey", {}),               # QUANTUM's "attach a dataset" is the answer
    ("Explain photosynthesis", {"agent": "athena"}),
])
def test_a_specialist_the_owner_chose_always_replies(consult, text, kwargs):
    reply, host = consult(text, "needs_clarification", host_args={"codes": ("missing_topic",)}, **kwargs)
    assert host.runs == 1 and reply == "SPECIALIST REPLY"


def test_dont_build_yet_still_reaches_a_security_review():
    route = classify("Don't build the web app yet; first do a security review of our authentication")
    assert route.agents == ("sentinel",)


def real_host(tmp_path):
    import os
    from core.prime.registry import AGENTS, Registry
    from core.prime.runtime import Coordinator
    root = Path(os.environ.get("JARVIS_TEST_AGENT_ROOT", AGENTS))
    if not (root / "ALTAS").is_dir():
        pytest.skip("Sibling specialist source tree unavailable")
    return Coordinator(Registry(root, tmp_path / "agents.json"))


def test_real_atlas_refusal_of_a_card_number_is_shown_not_handed_to_the_model(tmp_path):
    from core.prime import desktop
    host = real_host(tmp_path)
    reply = asyncio.run(desktop.consult("Work out compound interest on my savings, card 4111 1111 1111 1111",
                                        threading.Event(), host=host))
    assert reply is not None and "4111" not in reply           # the refusal reaches the owner; JARVIS never sees None


def test_real_specialist_dead_end_is_handed_back(tmp_path):
    from core.prime import desktop
    host = real_host(tmp_path)
    assert asyncio.run(desktop.consult("review my code for bugs", threading.Event(), host=host)) is None
