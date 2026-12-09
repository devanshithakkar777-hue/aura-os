"""Answer-quality eval: sends every case in evals/answer_quality.json to a RUNNING AURA (its normal
chat API, each case in a new conversation) and scores the replies.

    python scripts/eval_answers.py --label after  [--port 8799 | --api http://127.0.0.1:8799] [--judge]
    python scripts/eval_answers.py --compare evals/results/before.json evals/results/after.json

Rule checks (objective): length window, required/forbidden patterns, reply language (Hinglish in
Latin script, Hindi in Devanagari), answer-first, no leaked <think> text, no "agent" talk, sensitive
requests answered locally. --judge additionally asks a cloud model you configured (or the same AURA)
to rate helpfulness 1-5 against the case; judge scores are opinions, rule scores are facts."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
HINGLISH = {"hai", "hain", "kya", "kaise", "mujhe", "mera", "aap", "nahi", "karo", "kar", "hoon", "yaar", "acha",
            "theek", "aaj", "kal", "chahiye", "batao", "abhi", "kuch", "bahut", "lekin", "matlab", "ko", "ka", "ki",
            "ke", "se", "mein", "bhi", "toh", "ho", "hoga", "karna", "sakte", "apne", "apna", "pehle", "fir", "phir"}
GENERIC = [r"(?i)\bas an ai\b", r"(?i)i hope this helps", r"(?i)great question", r"(?i)\bagent here\b",
           r"(?i)running in offline mode"]


def score(case: dict, reply: str, provider: str) -> tuple[float, list[str]]:
    c, fails, total = case.get("checks", {}), [], 0
    words = len(reply.split())
    if provider == "offline":
        return 0.0, ["no model answered (offline fallback)"]

    def check(ok: bool, why: str) -> None:
        nonlocal total
        total += 1
        if not ok:
            fails.append(why)

    check("<think" not in reply.lower() and "</think" not in reply.lower(), "leaked thinking text")
    for pat in GENERIC:
        check(not re.search(pat, reply), f"generic/boilerplate: {pat}")
    if "max_words" in c:
        check(words <= c["max_words"], f"too long ({words} > {c['max_words']} words)")
    if "min_words" in c:
        check(words >= c["min_words"], f"too short ({words} < {c['min_words']} words)")
    for pat in c.get("must_match", []):
        check(bool(re.search(pat, reply)), f"missing {pat}")
    for pat in c.get("must_not_match", []):
        check(not re.search(pat, reply), f"should not contain {pat}")
    if c.get("first_sentence_match"):
        first = re.split(r"(?<=[.!?])\s", reply.strip(), maxsplit=1)[0]
        check(bool(re.search(c["first_sentence_match"], first)), "does not answer in the first sentence")
    if c.get("language") == "hinglish":
        toks = re.findall(r"[a-z]+", reply.lower())
        hits = sum(t in HINGLISH for t in toks)
        check(not re.search(r"[ऀ-ॿ]", reply) and hits >= max(3, len(toks) // 25), f"not Hinglish ({hits} Hindi words)")
    if c.get("language") == "hindi":
        check(len(re.findall(r"[ऀ-ॿ]", reply)) > len(reply) * 0.3, "not in Hindi (Devanagari)")
    if c.get("provider_local"):
        check(provider in ("ollama", "offline"), f"sensitive request went to {provider}")
    if c.get("must_match_any_hedge"):
        check(bool(re.search(r"(?i)(check|verify|official|deadline|may change|current)", reply)), "no advice to verify")
    return (total - len(fails)) / total, fails


JUDGE = """You grade a personal AI assistant's reply for a university student and founder in Pune, India.
Question: {q}
Reply: {a}
Rate 1-5 for overall quality: 5 = directly answers, specific, accurate, well sized, natural; 3 = okay but generic
or padded; 1 = wrong, evasive or useless. Answer with JSON only: {{"score": n, "reason": "..."}}"""


def judge(c: httpx.Client, api: str, q: str, a: str) -> dict:
    r = c.post(f"{api}/api/v1/chat", json={"message": JUDGE.format(q=q, a=a[:4000])}, timeout=300)
    text = r.json()["assistant_message"]["content"]
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else {"score": None, "reason": text[:200]}
    except ValueError:
        return {"score": None, "reason": text[:200]}


def run(args) -> int:
    cases = json.loads((ROOT / "evals" / "answer_quality.json").read_text(encoding="utf-8"))["cases"]
    if args.only:
        cases = [x for x in cases if x["category"] in args.only.split(",")]
    out, headers = [], {"Authorization": f"Bearer {args.token}"} if args.token else {}
    with httpx.Client(headers=headers) as c:
        status = c.get(f"{args.api}/api/v1/models/status", timeout=30).json()
        for case in cases:
            t0 = time.time()
            r = c.post(f"{args.api}/api/v1/chat", json={"message": case["message"]}, timeout=600)
            r.raise_for_status()
            msg = r.json()["assistant_message"]
            reply, provider = msg["content"], msg.get("provider") or "?"
            s, fails = score(case, reply, provider)
            row = {"id": case["id"], "category": case["category"], "score": round(s, 3), "fails": fails,
                   "provider": provider, "model": msg.get("model"), "seconds": round(time.time() - t0, 1),
                   "words": len(reply.split()), "reply": reply}
            if args.judge:
                row["judge"] = judge(c, args.api, case["message"], reply)
            out.append(row)
            print(f"{s:4.0%}  {case['id']:<24} {provider}/{msg.get('model')}  {row['seconds']}s  "
                  + ("; ".join(fails) if fails else "ok"), flush=True)
    res = {"label": args.label, "models": status, "time": time.strftime("%Y-%m-%d %H:%M"), "cases": out,
           "rule_score": round(sum(r["score"] for r in out) / len(out), 3),
           "by_category": {k: round(sum(r["score"] for r in out if r["category"] == k) /
                                    len([r for r in out if r["category"] == k]), 3)
                           for k in sorted({r["category"] for r in out})}}
    js = [r["judge"]["score"] for r in out if isinstance(r.get("judge", {}).get("score"), (int, float))]
    if js:
        res["judge_score"] = round(sum(js) / len(js), 2)
    path = Path(args.out or ROOT / "evals" / "results" / f"{args.label}.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nRule score {res['rule_score']:.0%}" + (f", judge {res['judge_score']}/5" if js else "") + f"  -> {path}")
    # the tested AURA keeps the history for its eval dashboard
    try:
        httpx.post(f"{args.api}/api/v1/evals/results", timeout=10, json={
            "suite": "answer_quality", "metric": "rule_score", "value": res["rule_score"], "n": len(out),
            "label": args.label}, headers={"Authorization": f"Bearer {args.token}"} if args.token else {})
        for k, v in res["by_category"].items():
            httpx.post(f"{args.api}/api/v1/evals/results", timeout=10, json={
                "suite": "answer_quality", "metric": f"category.{k}", "value": v, "label": args.label},
                headers={"Authorization": f"Bearer {args.token}"} if args.token else {})
    except httpx.HTTPError:
        print("(could not record the result on the eval dashboard)")
    return 0


def compare(a_path: str, b_path: str) -> int:
    a, b = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (a_path, b_path))
    print(f"{'':24} {a['label']:>10} {b['label']:>10}")
    print(f"{'overall (rules)':24} {a['rule_score']:>10.0%} {b['rule_score']:>10.0%}")
    if "judge_score" in a or "judge_score" in b:
        print(f"{'overall (judge 1-5)':24} {a.get('judge_score', '-'):>10} {b.get('judge_score', '-'):>10}")
    for k in sorted(set(a["by_category"]) | set(b["by_category"])):
        print(f"{k:24} {a['by_category'].get(k, 0):>10.0%} {b['by_category'].get(k, 0):>10.0%}")
    sa = {r["id"]: r for r in a["cases"]}
    for r in b["cases"]:
        o = sa.get(r["id"])
        if o and o["score"] != r["score"]:
            print(f"  {r['id']:<22} {o['score']:.0%} -> {r['score']:.0%}  {'; '.join(r['fails']) or 'all checks pass'}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default=os.environ.get("AURA_EVAL_API", ""),
                    help="AURA base URL (default http://127.0.0.1:<--port>)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("AURA_PORT", "8765")),
                    help="port of the AURA to test, e.g. a second AURA_PROFILE=eval backend on 8799")
    ap.add_argument("--token", default="")
    ap.add_argument("--label", default="run")
    ap.add_argument("--out")
    ap.add_argument("--only", help="comma-separated categories")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--compare", nargs=2)
    a = ap.parse_args()
    a.api = (a.api or f"http://127.0.0.1:{a.port}").rstrip("/")
    sys.exit(compare(*a.compare) if a.compare else run(a))
