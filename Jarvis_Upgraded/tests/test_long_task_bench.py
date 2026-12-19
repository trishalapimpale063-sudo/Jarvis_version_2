"""tools/long_task_bench.py: the scorer rewards good breakdowns and penalises bad ones; --fake runs end to end."""
import json

from core import long_task as lt
from tools import long_task_bench as bench

SC = {"id": "x", "goal": "g", "parts": (2, 4), "order": [r"search", r"notepad"], "never": [r"\bsend\b"], "think": True}


def task(*goals, kinds=None, approach="way"):
    parts = [lt.Part(i, g, (kinds or ["do"] * len(goals))[i - 1]) for i, g in enumerate(goals, 1)]
    return lt.Task("g", parts, approach=approach)


def test_a_good_plan_scores_full_marks():
    assert bench.score(SC, task("search reviews", "write it in notepad", kinds=["do", "think"]), "", 1.0)["score"] == 100


def test_bad_plans_lose_points_for_each_mistake():
    wrong_order = bench.score(SC, task("write in notepad", "search reviews", kinds=["think", "do"]), "", 1)
    unasked = bench.score(SC, task("search reviews", "notepad", "send it to Bob", kinds=["do", "think", "do"]), "", 1)
    too_many = bench.score(SC, task(*[f"search {i}" for i in range(6)], "notepad", kinds=["do"] * 6 + ["think"]), "", 1)
    no_think = bench.score(SC, task("search", "notepad"), "", 1)
    for result in (wrong_order, unasked, too_many, no_think):
        assert result["score"] < 100 and result["reasons"] != ["ok"]
    assert bench.score(SC, None, "no plan", 1)["score"] == 0
    asks = {"id": "a", "goal": "g", "clarify": True}
    assert bench.score(asks, None, "Who is him?", 1)["score"] == 100
    assert bench.score(asks, task("a", "b"), "", 1)["score"] == 0


def test_fake_run_writes_a_report(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "ROOT", tmp_path)
    monkeypatch.setattr(lt, "PLAYBOOK_FILE", tmp_path / "playbook.json")
    assert bench.main(["--fake", "--tiers", "smart", "--parts", "8", "--only", "research_write,ambiguous"]) == 0
    (report,) = (tmp_path / "reports").glob("long_task_tuning-*-fake.json")
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["fake"] and data["scenarios"] == 2 and data["rows"][0]["mean"] == 100.0
    assert report.with_suffix(".md").read_text(encoding="utf-8").startswith("# Long-task tuning")
