"""The golden set gate (evals/run_golden.py, evals/judge.py). All offline: the "judge" is a small
function written here, so each test decides the score. No key, no cost.
From the Lab 9 template (AIPSD-F26-main/W9/Lab-9/templates/test_judge.py), adapted to Vein."""
from collections import Counter

import pytest
import yaml

from evals import run_golden
from evals.judge import judge as real_judge
from evals.run_golden import passes, score
from src.answer import ask
from src.retrieve import ROOT

ITEM = {"question": "How does the Caesar cipher work?", "expect": "answered",
        "must_cite": ["caesar.md"], "must_mention": ["shifts"]}
GOOD = {"status": "answered",
        "text": "The Caesar cipher shifts every letter of the alphabet by a fixed number of places [1].",
        "cited": ["caesar.md"],
        "sources": "[1] (caesar.md) The Caesar cipher shifts every letter of the alphabet by a fixed number of places."}
REFUSED = {"status": "refused", "text": "I can't answer that from my sources.", "cited": [], "sources": ""}


def a_judge(points, reason="because"):
    """A fake judge that always gives the same score, and remembers what it was asked."""
    calls = []

    def judge(question, sources, answer):
        calls.append(answer)
        return points, reason
    judge.calls = calls
    return judge


# --- the five course tests ------------------------------------------------------------------

def test_a_good_answer_passes_both_checks():
    assert passes(ITEM, GOOD, judge=a_judge(0.9)) == (True, [])


def test_a_low_judge_score_fails_with_the_reason_in_words():
    ok, why = passes(ITEM, GOOD, judge=a_judge(0.4, "a claim is not in the sources"))
    assert not ok and why == ["judge 0.40: a claim is not in the sources"]


def test_the_judge_is_not_paid_when_a_code_check_already_failed():
    judge = a_judge(1.0)
    wrong = dict(GOOD, cited=[])                                   # right words, no source
    ok, why = passes(ITEM, wrong, judge=judge)
    assert not ok and judge.calls == []


def test_a_refusal_is_checked_by_code_only():
    judge = a_judge(0.0)
    assert passes({"question": "?", "expect": "refused"}, REFUSED, judge=judge) == (True, [])
    assert judge.calls == []


def test_must_match_fails_an_answer_in_the_wrong_shape():
    item = {"expect": "answered", "must_match": r"^[^.!?]*\[\d+\]\.?$"}      # g10: one cited sentence
    assert score(item, dict(GOOD, text="The keyword picks a Caesar shift for each letter [1]."))[0]
    assert not score(item, dict(GOOD, text="It picks a shift [1]. The keyword repeats [1]."))[0]
    assert not score(item, dict(GOOD, text="The keyword picks a Caesar shift for each letter."))[0]


# --- Vein-specific ----------------------------------------------------------------------------

def test_golden_set_has_the_course_mix_and_a_why_for_every_item():
    spec = yaml.safe_load((ROOT / "evals" / "golden.yaml").read_text(encoding="utf-8"))
    assert spec["threshold"] >= 0.70                               # never lowered
    items = spec["items"]
    assert Counter(i["type"] for i in items) == {"factual": 3, "reasoning": 2, "edge": 2,
                                                  "refusal": 2, "format": 1}
    assert len({i["id"] for i in items}) == 10
    corpus = {p.name for p in (ROOT / "data" / "corpus").glob("*.md")}
    for i in items:
        assert i["expect"] in ("answered", "refused") and i["why"].strip()
        assert set(i.get("must_cite", [])) <= corpus


def test_a_judge_reply_that_is_not_json_is_a_fail_not_a_pass(monkeypatch):
    monkeypatch.setattr("evals.judge.one_call", lambda *a, **k: {"content": "Looks great to me!"})
    assert real_judge("q", "s", "a") == (0.0, "the judge's reply could not be read")
    monkeypatch.setattr("evals.judge.one_call", lambda *a, **k: {"content": 'Sure. {"score": 0.8, "reason": "ok"}'})
    assert real_judge("q", "s", "a") == (0.8, "ok")


def test_judge_reads_the_real_source_text(tmp_path):
    r = ask("How does the Caesar cipher work?", log_path=tmp_path / "a.jsonl")
    assert r["sources"][0]["source"] == "caesar.md" and "shifts every letter" in r["sources"][0]["text"]
    assert [s["n"] for s in r["sources"]] == [c["n"] for c in r["citations"]]
    assert ask("What is the best way to hash passwords?", log_path=tmp_path / "a.jsonl")["sources"] == []


def test_gate_exits_1_below_the_threshold(monkeypatch, tmp_path):
    monkeypatch.setattr(run_golden, "RESULTS", tmp_path)
    monkeypatch.setattr(run_golden, "ANSWER_LOG", tmp_path / "golden.jsonl")
    monkeypatch.setattr(run_golden, "ask", lambda q, live=True: REFUSED)      # everything refused
    assert run_golden.main(["--no-judge"]) == 1                    # only the 2 refusal items pass
    report = yaml.safe_load(next(tmp_path.glob("*.json")).read_text())
    assert report["passed"] == 2 and report["pass_rate"] == 0.2


def test_a_failed_model_call_exits_2_not_1(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(run_golden, "RESULTS", tmp_path)
    monkeypatch.setattr(run_golden, "ANSWER_LOG", tmp_path / "golden.jsonl")
    monkeypatch.delenv("VEIN_OFFLINE")                             # live, but no key
    assert run_golden.main(["--no-judge"]) == 2
    assert "OPENROUTER_API_KEY is not set" in capsys.readouterr().err
    assert list(tmp_path.glob("*.json")) == []                     # no result file for a non-run


@pytest.mark.parametrize("flag", [[], ["--no-judge"]])
def test_extractive_mode_never_calls_a_model(monkeypatch, tmp_path, flag):
    monkeypatch.setattr(run_golden, "RESULTS", tmp_path)
    monkeypatch.setattr(run_golden, "ANSWER_LOG", tmp_path / "golden.jsonl")
    monkeypatch.delenv("VEIN_OFFLINE")                             # a model call would fail loudly
    run_golden.main(["--extractive", *flag])
    report = yaml.safe_load(next(tmp_path.glob("*.json")).read_text())
    assert report["mode"] == "extractive" and report["judge_model"] is None and report["usage"] == {}


def test_every_judge_score_is_kept_in_the_result_file(monkeypatch, tmp_path):
    """Audit A2 compares our own verdicts with the judge's, so its score and reason are saved."""
    monkeypatch.setattr(run_golden, "RESULTS", tmp_path)
    monkeypatch.setattr(run_golden, "ANSWER_LOG", tmp_path / "golden.jsonl")
    report = run_golden.run(ask=lambda q, live=True: GOOD if "Caesar" in q else REFUSED,
                            judge=a_judge(0.8, "supported by [1]"))
    rows = {r["id"]: r for r in report["items"]}
    assert rows["g1"]["judge"] == {"score": 0.8, "reason": "supported by [1]"}
    assert rows["g5"]["judge"] is None                             # a refusal is never judged
