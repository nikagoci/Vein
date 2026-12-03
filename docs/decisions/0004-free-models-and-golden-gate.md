# 0004 — Free models, a judge from another family, and the golden set gate

- Status: proposed · Date: 2026-12-03

## Decision
- Answers: `google/gemma-4-31b-it:free` (OpenRouter), the new `DEFAULT_MODEL` in `src/llm.py`. Override with `VEIN_MODEL`.
- Judge: `nvidia/nemotron-3-ultra-550b-a55b:free` in `evals/judge.py`, a different company from the answer model (course rule, Lab 9). Override with `VEIN_JUDGE_MODEL`.
- Golden set: 10 questions in `evals/golden.yaml` (3 factual, 2 reasoning, 2 edge, 2 refusal, 1 format), threshold 0.70. `python -m evals.run_golden` exits 1 below it.
- CI: `.github/workflows/golden.yml` runs the gate live on pull requests that touch `src/`, `evals/`, `data/corpus/`, `requirements.txt` or the workflow. The offline `tests / pytest` job is unchanged.

## Why
- The team has no paid OpenRouter credit; `:free` models need none. Cost is logged as 0 for them (`cost_usd()` in `src/llm.py`), which is the true cost.
- Free models have a daily request limit. One golden run is about 8 answer calls and up to 8 judge calls (refusals below the 0.3 threshold call no model), so the gate runs only when a change can affect an answer.
- What a paid run would cost is still reported: each run sums its measured tokens and prices them on `google/gemini-3.8-flash` (`paid_estimate_usd` in the result file). Prices were read from openrouter.ai on 2026-12-03.
- The judge never sees an answer that already failed a code check, and an unreadable judge reply scores 0, not a pass.
- The grounding safeguards are unchanged: the 0.3 refusal threshold (decision 0002) and `check_citations()` still decide every answer before the judge sees it.

## Consequences
- A free model that is busy or out of requests makes the run fail with exit code 2 ("model call failed, no result"), not 1. That is not a golden-set result and is rerun, not counted.
- Retries: the OpenAI SDK retries 429/5xx and dropped connections (`MAX_RETRIES = 3`); one call may take up to `TIMEOUT_S = 60` seconds.
- Free models can change or disappear. Switching to a paid model is one environment variable, `VEIN_MODEL`, plus a price line in `PRICES`.
- The extractive mode stays available (`--extractive`): no model, no key, free. On 2026-12-03 it scored 6/10 on the new set (`evals/results/2026-12-03-1330-golden-extractive-nojudge.json`): g6, g7 and g8 fail at retrieval, g10 fails the one-sentence format.
