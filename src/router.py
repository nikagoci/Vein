"""Lab 8 · Fallback Chain. Every model call in Vein goes through complete() here.

From the Lab 8 starter (AIPSD-F26-main/Lab-8/templates/router_starter.py); the plan behind the
settings is docs/fallback-plan.md.

  the chain   for each job ("answer", "judge"), an ordered list of free OpenRouter models. Ask the
              first; if its provider is busy, down or slow, ask the next.
  the limit   one model gets TIMEOUT_S seconds. Slow counts as down.
  the cache   off (CACHE_TTL_S = 0): the golden gate must ask the model every time, or it proves
              nothing about the model.

Two rules on top of the starter:
  * The daily free limit (50 requests a day for the whole account, all ':free' models together)
    stops the chain at once: every other free model would refuse too, so trying them only adds
    refusals. llm.DailyLimitReached is raised to the caller.
  * The judge is never from the same company as the answering model (decision 0004): the two
    chains share no company, and judge_chain() drops any overlap an override could create.

Every attempt writes one line to logs/router.jsonl: job, outcome, model, place in the chain,
latency. Never the question text. `python -m src.router` prints the summary.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from src import llm
from src.llm import DailyLimitReached, ModelUnavailable

# Free models listed by https://openrouter.ai/api/v1/models on 4 December 2026.
CHAINS = {
    "answer": ["recursive/flint-v1.1:free",            # the model our golden set was run against
               "google/gemma-4-31b-it:free",
               "google/gemma-4-26b-a4b-it:free"],
    "judge": ["nvidia/nemotron-3-ultra-550b-a55b:free",  # the judge of every A2 score so far
              "nvidia/nemotron-3.5-super-vl:free",
              "baidu/ernie-5.5-flash-preview:free"],
}
TIMEOUT_S = 30        # our free-model median is about 5.5 s (logs/usage.jsonl); 30 s means it is not coming
CACHE_TTL_S = 0       # 0 = never reuse an answer (see the docstring)
SORRY = ("Vein cannot reach its answer models right now, so your question was not answered. "
         "Nothing was saved except the usual log line. Please try again in a few minutes.")

CACHE: dict[str, tuple[float, dict]] = {}


def log_path() -> Path:
    return Path(os.environ.get("ROUTER_LOG", llm.ROOT / "logs" / "router.jsonl"))


def company(model: str) -> str:
    return model.split("/", 1)[0].lstrip("~")


def chain(job: str) -> list[str]:
    """The chain for a job. VEIN_MODEL / VEIN_JUDGE_MODEL put one model in front (kept from before
    the router, so a run can still be pinned to one model)."""
    override = os.environ.get({"answer": "VEIN_MODEL", "judge": "VEIN_JUDGE_MODEL"}.get(job, ""))
    models = CHAINS[job]
    return [override] + [m for m in models if m != override] if override else list(models)


def judge_chain(answer_model: str | None = None) -> list[str]:
    """The judge chain without any model from the answering model's company."""
    banned = {company(answer_model)} if answer_model else {company(m) for m in chain("answer")}
    return [m for m in chain("judge") if company(m) not in banned]


def temporary(error: Exception) -> bool:
    """Is the next model worth a try? Busy (429), down (5xx), slow (timeout), gone or no longer free
    (404, 402): yes, that is the provider's problem. A wrong key (401), a refused request (400, 403)
    or any other exception is ours, and another model will not fix it: it is raised."""
    if isinstance(error, DailyLimitReached):
        return False
    if isinstance(error, ModelUnavailable):
        return error.status in (None, 402, 404, 408, 429, 500, 502, 503, 504)
    name = type(error).__name__
    return ("Timeout" in name or "Connection" in name
            or getattr(error, "status_code", None) in (402, 404, 408, 429, 500, 502, 503, 504))


def complete(messages: list[dict], tools: list[dict] | None = None, job: str = "answer",
             call=None, models: list[str] | None = None) -> dict:
    """Ask the chain for `job` in order. Returns the first answer, with "model" set to the model that
    gave it, or {"content": SORRY, "degraded": True, "error": <last error>} when every model failed."""
    call = call or llm.one_call
    models = models if models is not None else chain(job)
    key = hashlib.sha256(json.dumps([job, messages], sort_keys=True).encode()).hexdigest()
    saved = CACHE.get(key)
    if saved and not tools and time.time() - saved[0] < CACHE_TTL_S:
        return note(job, "cache", saved[1])
    last = None
    for place, model in enumerate(models, start=1):
        started = time.perf_counter()
        try:
            answer = call(messages, tools or [], timeout=TIMEOUT_S, model=model,
                          kind={"answer": "chat"}.get(job, job))     # usage.jsonl keeps its "chat" / "judge" kinds
        except Exception as error:
            if not temporary(error):
                note(job, "stopped", model=model, place=place, why=type(error).__name__)
                raise
            note(job, "failed", model=model, place=place, why=f"{type(error).__name__} {getattr(error, 'status', '') or ''}".strip())
            last = error
            continue
        answer = {**answer, "model": model}
        if not tools and CACHE_TTL_S > 0:
            CACHE[key] = (time.time(), answer)
        return note(job, "ok", answer, model=model, place=place,
                    ms=int((time.perf_counter() - started) * 1000))
    return note(job, "exhausted", {"content": SORRY, "tool_calls": [], "degraded": True, "error": last})


def note(job: str, outcome: str, answer: dict | None = None, **fields) -> dict | None:
    """One line per attempt, no question text."""
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": round(time.time(), 3), "job": job, "outcome": outcome, **fields}) + "\n")
    return answer


def summary(path: Path | None = None) -> dict:
    """Read the log, count what happened. `python -m src.router` prints it."""
    path = path or log_path()
    lines = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
    count = lambda outcome: sum(1 for x in lines if x["outcome"] == outcome)      # noqa: E731
    ok = sorted(x["ms"] for x in lines if x["outcome"] == "ok")
    return {"requests": count("ok") + count("cache") + count("exhausted") + count("stopped"),
            "answered_by_first_model": sum(1 for x in lines if x["outcome"] == "ok" and x["place"] == 1),
            "answered_by_a_fallback": sum(1 for x in lines if x["outcome"] == "ok" and x["place"] > 1),
            "answered_from_cache": count("cache"),
            "sorry_message": count("exhausted"),
            "stopped_daily_limit_or_bug": count("stopped"),
            "failed_attempts": count("failed"),
            "median_ms": ok[len(ok) // 2] if ok else None}


if __name__ == "__main__":
    for name, value in summary().items():
        print(f"{name:<28} {value}")
