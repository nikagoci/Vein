"""Audit B3: a user can delete what Vein logged about their questions."""
import json

import pytest

from src.answer import ask, forget
from src.cli import main
from src.retrieve import load_chunks


def _lines(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]


def test_forget_removes_only_that_question(tmp_path):
    log = tmp_path / "u.jsonl"
    ask("How does the Caesar cipher work?", load_chunks(), log_path=log)
    ask("What is the best way to hash passwords?", load_chunks(), log_path=log)
    log.open("a").write(json.dumps({"kind": "chat", "tokens_in": 5}) + "\n")   # model-call line, no text

    assert forget("  how does the caesar cipher WORK? ", paths=[log]) == 1
    left = _lines(log)
    assert [l.get("question") for l in left] == ["What is the best way to hash passwords?", None]


def test_forget_everything_keeps_lines_without_text(tmp_path):
    log = tmp_path / "u.jsonl"
    ask("How does the Caesar cipher work?", load_chunks(), log_path=log)
    log.open("a").write(json.dumps({"kind": "chat", "tokens_in": 5}) + "\n")
    assert forget(everything=True, paths=[log, tmp_path / "missing.jsonl"]) == 1
    assert _lines(log) == [{"kind": "chat", "tokens_in": 5}]


def test_forget_needs_exactly_one_target():
    with pytest.raises(ValueError):
        forget()
    with pytest.raises(ValueError):
        forget("q", everything=True)


def test_cli_forget_uses_the_answer_log(tmp_path, monkeypatch, capsys):
    log = tmp_path / "answers.jsonl"
    monkeypatch.setenv("VEIN_ANSWER_LOG", str(log))
    ask("How does the Caesar cipher work?", load_chunks(), log_path=log)
    monkeypatch.setattr("src.answer.ROOT", tmp_path)      # keep the real logs/ out of the test
    main(["forget", "--all"])
    assert "Deleted 1" in capsys.readouterr().out
    assert log.read_text() == ""
