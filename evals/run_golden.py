"""Run the golden set, check every answer, and exit 1 when the pass rate is below the threshold.

From the Lab 9 starter (AIPSD-F26-main/W9/Lab-9/templates/run_golden_starter.py), with ask()
filled in for Vein. This is the golden set gate in CI (.github/workflows/ci.yml, job "golden").

    python -m evals.run_golden               live: the model in src/llm.py answers, then the judge
    python -m evals.run_golden --no-judge    live answers, code checks only
    python -m evals.run_golden --extractive  no model and no judge: answers are extracted from the
                                             sources (the Lab 4 behaviour, free, no key)

Live needs OPENROUTER_API_KEY. Exit codes: 0 at or above the threshold, 1 below it,
2 when a model call failed (busy, out of free requests, no key), which is not a golden-set result.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # also works as python evals/run_golden.py
from evals.judge import JUDGE_MODEL, THRESHOLD, judge  # noqa: E402
from src import llm, router  # noqa: E402
from src.answer import ask as vein_ask  # noqa: E402
from src.retrieve import ROOT  # noqa: E402

GOLDEN = ROOT / "evals" / "golden.yaml"
RESULTS = ROOT / "evals" / "results"
ANSWER_LOG = ROOT / "logs" / "golden.jsonl"


def ask(question: str, live: bool = True) -> dict:
    """One question through Vein's real ask(): the same retrieval, threshold and citation check
    the CLI and the MCP tool use.

    status    "answered" or "refused"
    text      the answer the user would read
    cited     the corpus files the answer cites
    sources   the text behind each [n], as one string: this is what the judge reads
    """
    r = vein_ask(question, generate=llm.generate if live else None, log_path=ANSWER_LOG)
    return {"status": "answered" if r["grounded"] else "refused",
            "text": r["answer"],
            "cited": [c["source"] for c in r["citations"]],
            "sources": "\n".join(f"[{s['n']}] ({s['source']}) {s['text']}" for s in r["sources"])}


def score(item: dict, result: dict) -> tuple[bool, list[str]]:
    """The code checks: free, instant, the same every time. Every reason for a failure is kept."""
    why = []
    if result["status"] != item["expect"]:
        why.append(f"expected {item['expect']}, got {result['status']}")
    if item["expect"] == "answered":
        why += [f"did not cite {c}" for c in item.get("must_cite", []) if c not in result["cited"]]
        text = result["text"].lower()
        why += [f"did not mention '{m}'" for m in item.get("must_mention", []) if m.lower() not in text]
        pattern = item.get("must_match")
        if pattern and not re.search(pattern, result["text"]):
            why.append(f"did not match the pattern {pattern}")
    return (not why), why


def passes(item: dict, result: dict, judge=judge) -> tuple[bool, list[str]]:
    ok, why = score(item, result)                      # code first
    if ok and judge and item["expect"] == "answered":  # the judge only reads what code let through
        points, reason = judge(item["question"], result["sources"], result["text"])
        if points < THRESHOLD:
            ok, why = False, [f"judge {points:.2f}: {reason}"]
    return ok, why


def usage_since(offset: int) -> dict:
    """Totals of the usage lines this run added to logs/usage.jsonl: the measured numbers for
    the Design Review token budget, plus what the same tokens would cost on a paid model."""
    path = llm.usage_log_path()
    lines = path.read_text(encoding="utf-8").splitlines()[offset:] if path.exists() else []
    out = {}
    for d in (json.loads(l) for l in lines):
        if "kind" not in d:
            continue
        k = out.setdefault(d["kind"], {"calls": 0, "tokens_in": 0, "tokens_out": 0, "latency_ms": [],
                                       "cost_usd": 0.0, "models": {}})
        k["calls"] += 1
        k["models"][d["model"]] = k["models"].get(d["model"], 0) + 1     # who answered: the router can fall back
        k["tokens_in"] += d["tokens_in"]
        k["tokens_out"] += d["tokens_out"]
        k["latency_ms"].append(d["latency_ms"])
        k["cost_usd"] += d["cost_usd"] or 0.0
    for k in out.values():
        lat = sorted(k.pop("latency_ms"))
        k["latency_ms_median"] = lat[len(lat) // 2]
        k["latency_ms_max"] = lat[-1]
        k["cost_usd"] = round(k["cost_usd"], 6)
        k["paid_estimate_usd"] = llm.cost_usd(llm.PAID_REFERENCE_MODEL, k["tokens_in"], k["tokens_out"])
    return out


def _lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


def run(ask=ask, judge=judge, live: bool = True) -> dict:
    spec = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    offset = _lines(llm.usage_log_path())
    rows = []
    for item in spec["items"]:
        result = ask(item["question"], live=live)
        scored = []                                    # what the judge said, kept for Audit A2

        def recording_judge(question, sources, answer):
            points, reason = judge(question, sources, answer)
            scored.append({"score": points, "reason": reason})
            return points, reason
        ok, why = passes(item, result, judge=recording_judge if judge else None)
        rows.append({"id": item["id"], "type": item["type"], "pass": ok, "why": why,
                     "status": result["status"], "cited": result["cited"], "answer": result["text"],
                     "judge": scored[0] if scored else None})
        print(f"{'PASS' if ok else 'FAIL'}  {item['id']:<4} {item['type']:<9}  {item['question']}"
              + (f"   [judge {scored[0]['score']:.2f}]" if scored else ""))
        for w in why:
            print(f"        {w}")
    passed = sum(r["pass"] for r in rows)
    mode = "live" if live else "extractive"
    report = {"passed": passed, "total": len(rows), "pass_rate": round(passed / len(rows), 2),
              "threshold": spec["threshold"], "mode": mode,
              "model": llm.model_name() if live else "none",
              "judge_model": JUDGE_MODEL if judge else None,
              # the chains in src/router.py; usage.<kind>.models says which model actually answered
              "answer_chain": router.chain("answer") if live else None,
              "judge_chain": router.judge_chain() if judge else None,
              "usage": usage_since(offset), "items": rows}
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{datetime.now():%Y-%m-%d-%H%M}-golden-{mode}{'' if judge else '-nojudge'}.json"
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"\n{passed}/{len(rows)} passed · pass rate {report['pass_rate']:.2f} · threshold {spec['threshold']}"
          f" · {mode} · model {report['model']} · judge {report['judge_model']}")
    for kind, u in report["usage"].items():
        print(f"  {kind}: {u['calls']} calls ({', '.join(f'{m} x{n}' for m, n in u['models'].items())}), {u['tokens_in']} tokens in / {u['tokens_out']} out, "
              f"median {u['latency_ms_median']} ms, cost ${u['cost_usd']} "
              f"(on {llm.PAID_REFERENCE_MODEL}: ${u['paid_estimate_usd']})")
    print(f"  -> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Vein golden set gate")
    ap.add_argument("--no-judge", action="store_true", help="code checks only, no judge model")
    ap.add_argument("--extractive", action="store_true", help="no model at all (implies --no-judge)")
    a = ap.parse_args(argv)
    live = not a.extractive
    try:
        report = run(ask=ask, judge=None if (a.no_judge or not live) else judge, live=live)
    except Exception as e:  # a failed model call is not a golden-set result: say so, exit 2
        if type(e).__module__.split(".")[0] not in ("openai", "httpx") and not isinstance(e, RuntimeError):
            raise
        print(f"\nmodel call failed, no result: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    return 0 if report["pass_rate"] >= report["threshold"] else 1


if __name__ == "__main__":
    sys.exit(main())
