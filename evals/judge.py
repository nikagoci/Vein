"""The judge: a second model that reads one answer against its sources and scores it 0 to 1.

From the Lab 9 starter (AIPSD-F26-main/W9/Lab-9/templates/judge_starter.py). It is asked one
narrow question, and it never sees an answer that already failed a code check (see passes() in
evals/run_golden.py). Every judge call is logged in logs/usage.jsonl with kind "judge".

The judge is a different model family from the one that writes the answers (decision 0004):
answers come from Recursive's Flint (src/llm.py DEFAULT_MODEL), the judge is NVIDIA's Nemotron.
Both are free OpenRouter models, each the first of a chain in src/router.py, and the two chains
share no company. VEIN_JUDGE_MODEL puts a model first in the judge chain.
"""
from __future__ import annotations

import json
import re

from src import router
from src.llm import ModelUnavailable, one_call

JUDGE_MODEL = router.judge_chain()[0]           # the first judge; the rest of the chain is in src/router.py
THRESHOLD = 0.70                               # the course standard; raise it later, never lower it

RUBRIC = """You are grading an answer from Vein, a study assistant that explains the Caesar, Vigenere and Rail Fence ciphers from its own notes, citing them as [1], [2].
Question: {question}
Sources the assistant was given:
{sources}
Answer: {answer}
Is every claim in the answer supported by the sources? Score from 0 to 1.
Reply with JSON only, like {{"score": 0.0, "reason": "one sentence"}}"""


def judge(question: str, sources: str, answer: str) -> tuple[float, str]:
    prompt = RUBRIC.format(question=question, sources=sources, answer=answer)
    reply = router.complete([{"role": "user", "content": prompt}], job="judge",
                            call=one_call, models=router.judge_chain())
    if reply.get("degraded"):                  # no judge answered: not a score, so not a pass or a fail
        raise reply["error"] or ModelUnavailable("the judge chain", None)
    found = re.search(r"\{.*\}", reply.get("content") or "", re.S)       # the JSON object in the reply
    try:
        data = json.loads(found.group(0))
        return float(data["score"]), str(data["reason"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return 0.0, "the judge's reply could not be read"             # no evidence is not a pass
