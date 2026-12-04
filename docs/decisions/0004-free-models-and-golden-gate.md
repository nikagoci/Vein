# 0004 — Free models, a judge from another family, and the golden set gate

- Status: proposed · Date: 2026-12-03

## Decision
- Answers: `recursive/flint-v1.1:free` (OpenRouter), the new `DEFAULT_MODEL` in `src/llm.py`. Override with `VEIN_MODEL`.
  First choice was `google/gemma-4-31b-it:free`; on the first live run (2026-12-03) it answered 429 "Provider returned error" every time, while Flint answered. Flint is small (about 2.5B active parameters) and built for coding, so it is the model to replace first if answers get worse.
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
- First live run (2026-12-03, `evals/results/2026-12-03-1348-golden-live.json`): 7/10, pass rate 0.70, exactly the threshold. 7 answer calls: 1193 tokens in, 3116 out (Flint writes long hidden reasoning: one answer of two sentences used 1240 output tokens), median 4.3 s, slowest 23 s. 5 judge calls: median 6.8 s. Cost $0; the same tokens on `google/gemini-3.8-flash` would cost about $0.019 per run.
- The extractive mode stays available (`--extractive`): no model, no key, free. On 2026-12-03 it scored 6/10 on the new set (`evals/results/2026-12-03-1330-golden-extractive-nojudge.json`): g6, g7 and g8 fail at retrieval, g10 fails the one-sentence format.
