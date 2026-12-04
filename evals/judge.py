"""The judge: a second model that reads one answer against its sources and scores it 0 to 1.

From the Lab 9 starter (AIPSD-F26-main/W9/Lab-9/templates/judge_starter.py). It is asked one
narrow question, and it never sees an answer that already failed a code check (see passes() in
evals/run_golden.py). Every judge call is logged in logs/usage.jsonl with kind "judge".

The judge is a different model family from the one that writes the answers (decision 0004):
answers come from Recursive's Flint (src/llm.py DEFAULT_MODEL), the judge is NVIDIA's Nemotron.
Both are free OpenRouter models. Override with VEIN_JUDGE_MODEL.
"""
from __future__ import annotations

import json
import os
import re

from src.llm import one_call

JUDGE_MODEL = os.environ.get("VEIN_JUDGE_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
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
    reply = one_call([{"role": "user", "content": prompt}], [], timeout=60, model=JUDGE_MODEL,
                     kind="judge")
    found = re.search(r"\{.*\}", reply.get("content") or "", re.S)       # the JSON object in the reply
    try:
        data = json.loads(found.group(0))
        return float(data["score"]), str(data["reason"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return 0.0, "the judge's reply could not be read"             # no evidence is not a pass
