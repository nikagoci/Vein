# 0005 — A fallback chain for every model call (Lab 8)

- Status: proposed · Date: 2026-12-04

## Decision
- Every model call goes through `complete()` in `src/router.py`: answers through the `answer` chain (Flint, then two Gemma models), judge calls through the `judge` chain (two Nemotron models, then Ernie). Settings and reasons: `docs/fallback-plan.md`.
- A busy, down, slow (30 s), removed (404) or no-longer-free (402) model moves to the next one. A wrong key (401), a refused request (400, 403) or a bug in our code is raised at once.
- The OpenRouter free daily limit stops the chain at once (`DailyLimitReached` in `src/llm.py`). It is detected from the 429's message ("per-day") or its `X-RateLimit-Limit` 50/1000 with `Remaining` 0.
- Real calls are kept 3.2 s apart (`VEIN_MIN_INTERVAL_S`), so one golden run stays under 20 requests a minute.
- The SDK retries once (`MAX_RETRIES = 1`, was 3): after that the router tries another model instead of the same busy one.
- No answer cache (`CACHE_TTL_S = 0`).
- `VEIN_MODEL` / `VEIN_JUDGE_MODEL` still work: they put a model first in the chain.

## Why
- On 2026-12-04 the golden gate on PR #10 stopped with exit 2 after two questions: the judge's one free model answered 429. One model was a single point of failure for the gate.
- OpenRouter's limits (docs, read 2026-12-04): free models allow 20 requests a minute and 50 a day for an account that bought less than 10 credits, 1000 a day with 10 or more. The daily limit is shared by every `:free` model, so a chain cannot get around it; it only gets around one busy provider. Trying more models after the daily limit would only add refusals.
- Fewer retries on one model means fewer of the 50 daily requests spent on a provider that is busy anyway.

## Consequences
- A golden run now takes about a minute longer (pacing) and can be answered by a fallback model; the result file lists the chains (`answer_chain`, `judge_chain`) and which model answered how often (`usage.<kind>.models`). A run answered by Gemma is not the same experiment as one answered by Flint: compare pass rates with that in mind.
- `logs/router.jsonl` gets one line per attempt (job, outcome, model, place, latency), never the question text. It is not tracked by git.
- The real fix for the daily limit is not code: 10 credits raise it to 1000 a day. The team decided to stay free (decision 0004).
