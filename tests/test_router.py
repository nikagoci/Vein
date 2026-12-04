"""src/router.py, all offline: the "provider" is a function written here, so each test decides
exactly which model is down. Tests 1 to 3 are the Lab 8 template tests; the rest are Vein's rules.
"""
from types import SimpleNamespace

import pytest

from src import llm, router
from src.retrieve import load_chunks
from src.router import CACHE, CHAINS, SORRY, complete, summary

JOB = "answer"
QUESTION = [{"role": "user", "content": "How does the Caesar cipher work?"}]
FIRST, SECOND = CHAINS[JOB][0], CHAINS[JOB][1]


class Down(Exception):
    status_code = 503


class OurBug(Exception):
    status_code = 400


def models(down=(), error=Down):
    """A fake provider. Models named in `down` raise; the others answer with their own name."""
    def call(messages, tools, timeout=None, model=None, kind=None):
        if model in down:
            raise error(f"{model} is down")
        return {"content": f"answered by {model}", "tool_calls": []}
    return call


@pytest.fixture(autouse=True)
def clean():
    CACHE.clear()        # the log goes to a temporary file (tests/conftest.py sets ROUTER_LOG)


# --- the three Lab 8 tests ---------------------------------------------------------------

def test_the_second_model_answers_when_the_first_is_down():
    answer = complete(QUESTION, job=JOB, call=models(down=[FIRST]))
    assert answer["content"] == f"answered by {SECOND}" and answer["model"] == SECOND
    assert summary()["answered_by_a_fallback"] == 1               # and the log says so


def test_everything_down_gives_a_sentence_not_a_stack_trace():
    answer = complete(QUESTION, job=JOB, call=models(down=CHAINS[JOB]))
    assert answer["content"] == SORRY and answer["degraded"] and answer["tool_calls"] == []
    assert isinstance(answer["error"], Down)                     # llm.generate() raises this one
    assert not CACHE                                              # an apology is never cached


def test_our_own_bug_is_raised_not_hidden_by_the_next_model():
    with pytest.raises(OurBug):
        complete(QUESTION, job=JOB, call=models(down=[FIRST], error=OurBug))


# --- Vein's rules ------------------------------------------------------------------------

def test_the_daily_free_limit_stops_the_chain_at_once():
    asked = []

    def call(messages, tools, timeout=None, model=None, kind=None):
        asked.append(model)
        raise llm.DailyLimitReached(model)

    with pytest.raises(llm.DailyLimitReached, match="04:00 in Tbilisi"):
        complete(QUESTION, job=JOB, call=call)
    assert asked == [FIRST]                       # the other free models share the limit: not asked
    assert summary()["stopped_daily_limit_or_bug"] == 1


def test_a_busy_free_model_is_worth_the_next_try_but_a_wrong_key_is_not():
    assert router.temporary(llm.ModelUnavailable(FIRST, 429))
    assert router.temporary(llm.ModelUnavailable(FIRST, 404))       # a free model that was removed
    assert router.temporary(llm.ModelUnavailable(FIRST, None))      # timeout, dropped connection
    assert not router.temporary(llm.ModelUnavailable(FIRST, 401))
    assert not router.temporary(KeyError("bug"))


def test_openrouter_daily_limit_is_told_apart_from_one_busy_provider():
    class RateLimit(Exception):
        status_code = 429

        def __init__(self, text, headers=None):
            super().__init__(text)
            self.response = SimpleNamespace(headers=headers or {})

    assert llm.is_daily_limit(RateLimit("Rate limit exceeded: free-models-per-day. Add 10 credits"))
    assert llm.is_daily_limit(RateLimit("x", {"X-RateLimit-Limit": "50", "X-RateLimit-Remaining": "0"}))
    assert not llm.is_daily_limit(RateLimit("Provider returned error: upstream is busy"))
    assert not llm.is_daily_limit(RateLimit("x", {"X-RateLimit-Limit": "20", "X-RateLimit-Remaining": "0"}))


def test_the_judge_never_comes_from_the_answering_models_company():
    answer_companies = {router.company(m) for m in CHAINS["answer"]}
    assert not answer_companies & {router.company(m) for m in CHAINS["judge"]}
    assert all(router.company(m) != "nvidia" for m in router.judge_chain("nvidia/some-model:free"))


def test_an_override_goes_first_and_is_not_asked_twice(monkeypatch):
    monkeypatch.setenv("VEIN_MODEL", SECOND)
    assert router.chain("answer") == [SECOND, FIRST] + CHAINS["answer"][2:]


def test_the_golden_gate_never_reuses_an_answer():
    complete(QUESTION, job=JOB, call=models())
    complete(QUESTION, job=JOB, call=models())
    assert summary()["answered_from_cache"] == 0 and not CACHE


def test_generate_falls_back_through_the_real_call_path(monkeypatch):
    """llm.generate() -> router -> llm.one_call() with a client whose first model is busy."""
    class Busy(Exception):
        __module__ = "openai._exceptions"
        status_code = 429

    def create(**kwargs):
        if kwargs["model"] == FIRST:
            raise Busy("Provider returned error")
        return SimpleNamespace(model=kwargs["model"], usage=None,
                               choices=[SimpleNamespace(message=SimpleNamespace(content="It shifts letters [1]."))])

    monkeypatch.delenv("VEIN_OFFLINE")
    monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    assert llm.generate("How does the Caesar cipher work?", load_chunks()[:1]) == "It shifts letters [1]."
    s = summary()
    assert s["failed_attempts"] == 1 and s["answered_by_a_fallback"] == 1
