# Vein

Three classical ciphers (Caesar, Vigenère, Rail Fence) plus a small grounded Q&A layer. Educational only, not secure.

    pip install -r requirements.txt
    python -m pytest -q                       # all offline, no model, no key
    python -m evals.run_golden --extractive   # golden set without a model -> evals/results/
    python -m src.cli encrypt vigenere "attack at dawn" lemon
    python -m src.cli ask "How does the Caesar cipher work?"
    python -m src.cli forget "How does the Caesar cipher work?"   # delete that question from the logs
    python -m src.cli forget --all            # delete every logged question

    # with a real model (free OpenRouter models, no credit needed); the key lives in your shell, never in a file
    export OPENROUTER_API_KEY=...             # optional: VEIN_MODEL / VEIN_JUDGE_MODEL=<openrouter model id>
    python -m src.cli ask --live "How does the Caesar cipher work?"
    python -m evals.run_golden                # the golden set gate: 10 questions, live answers, then the judge;
                                              # exits 1 below 0.70 (decision 0004). --no-judge skips the judge

Layout: `src/` (ciphers, `retrieve.py`, `answer.py`, `llm.py`, `router.py` (every model call: a fallback chain of free models, `docs/fallback-plan.md`), `cli.py`) · `data/corpus/` (4 documents) · `tests/` · `evals/` · `docs/decisions/` · `logs/usage.jsonl` (one line per answer or refusal, and one `kind: "chat"` line per model call with tokens, cost and latency). Questions stay in the logs until you delete them with `forget`; it also cleans `logs/golden.jsonl` and the file named by `VEIN_ANSWER_LOG`, and keeps the lines that hold no text.

Grounding rules: refuse before any model call when no chunk scores above the threshold; every sentence must cite a retrieved `[n]`, otherwise the answer is refused. Answers are extracted from the sources by default; `--live` (or `generate=llm.generate` in `ask()`) uses the model in `src/llm.py`, and its output goes through the same citation check (`docs/decisions/0003-model-path-opt-in.md`).

Tools a model can call (`docs/tool-contracts.md`): `encrypt_vigenere` and `ask_cipher_docs` (grounded Q&A, read-only), served over MCP with `python -m src.mcp_server` (SDK 2). Every call through `src/act.py` writes one line to `logs/tools.jsonl`.

Golden set gate: `evals/golden.yaml` (10 questions, 3 factual · 2 reasoning · 2 edge · 2 refusal · 1 format), scored by code checks and a judge model from a different family (`evals/judge.py`). CI runs it live on pull requests that can change an answer (`.github/workflows/golden.yml`); each result file also records tokens, latency and what the run would cost on a paid model.

Known limits: wrong-key decryption cannot be detected (see `data/corpus/limits.md`); retrieval is keyword-based, so synonyms are missed; the 0.3 threshold is tuned on five questions (see `docs/decisions/0002-threshold.md`).
