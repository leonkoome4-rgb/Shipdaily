"""Step 1: find real problems Kenyan developers complain about, and score them.

  python3 find.py            search, score, save data/problems.json and print the top 5
"""
import json
from datetime import date

import config as C
import llm
import sources

HISTORY = C.DATA / "history.json"

EXTRACT = """You are researching real problems that software developers in Kenya face.
Below are posts from Reddit, Stack Overflow, Hacker News and GitHub. Find concrete, recurring pain points
that a SMALL single-page web tool could genuinely fix or ease.

A fix must work as ONE static web page with no backend, no login, no paid API and no secret keys:
calculators, generators, validators, formatters, checklists, converters, simulators, decoders,
interactive explainers, templates. It must NOT pretend to call live services (M-Pesa, KRA, banks).

Skip: vague complaints ("tech jobs are hard"), anything needing a server or real money flow,
anything an existing well-known free tool already solves well.

Posts:
{posts}

Reply with JSON only:
{{"problems": [{{"problem": "the pain in a developer's own plain words",
  "evidence": ["post url", "..."], "quote": "a short phrase from a post that shows the pain",
  "fix_idea": "what the one-page tool does, concretely", "kenya_specific": true}}]}}"""

RANK = """These are candidate problems Kenyan developers face, collected from real posts.
Already built before (don't repeat these or near-copies): {history}

Candidates:
{cands}

Merge duplicates. Score each 1-5 on:
- pain: how much it hurts (time, money, stress)
- frequency: how many posts / people show it
- buildable: can a great single static page truly fix it (no backend, no secrets)?
- demoable: will a 20-second phone video make the value obvious?
- kenya: is it specific to Kenya / M-Pesa / local context (5) or generic (1)?

Reply with JSON only, best first, max 8:
{{"problems": [{{"id": "short-slug", "problem": "...", "who": "which developers", "quote": "...",
  "evidence": ["url", "..."], "fix_idea": "...", "why_now": "one sentence",
  "scores": {{"pain": 0, "frequency": 0, "buildable": 0, "demoable": 0, "kenya": 0}}}}]}}"""


def history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def remember(problem):
    h = history()
    h.append({"date": str(date.today()), "id": problem["id"], "problem": problem["problem"]})
    HISTORY.write_text(json.dumps(h, indent=1))


def total(p):
    s = p.get("scores", {})
    # buildable and demoable count double: a great problem we can't build or show is useless here
    return s.get("pain", 0) + s.get("frequency", 0) + 2 * s.get("buildable", 0) + 2 * s.get("demoable", 0) + s.get("kenya", 0)


def find():
    print("🔎 Searching for problems ...")
    posts = sources.gather()
    if not posts:
        raise SystemExit("No posts found (offline?). Try again, or run with --problem \"...\" to give one yourself.")
    posts.sort(key=lambda p: (p.get("votes", 0) or 0) + 2 * (p.get("comments", 0) or 0), reverse=True)
    posts = posts[:240]
    print(f"🧠 Reading {len(posts)} posts ...")
    cands = []
    for i in range(0, len(posts), 60):
        chunk = "\n\n".join(f"[{p['source']}] {p['title']}\n{p['text'][:500]}\nURL: {p['url']}"
                            for p in posts[i:i + 60])
        res = llm.ask(EXTRACT.format(posts=chunk), kind="extract", model=C.FAST_MODEL, max_tokens=4000)
        cands += res.get("problems", [])
    if not cands:
        raise SystemExit("Claude found no buildable problems in these posts. Try again later.")
    print(f"📊 Scoring {len(cands)} candidates ...")
    past = [h["problem"] for h in history()][-40:]
    res = llm.ask(RANK.format(history=json.dumps(past) or "none", cands=json.dumps(cands)[:60000]), kind="rank",
                  max_tokens=6000)
    probs = res.get("problems", [])
    for p in probs:
        p["total"] = total(p)
    probs.sort(key=lambda p: p["total"], reverse=True)
    (C.DATA / "problems.json").write_text(json.dumps(probs, indent=1))
    return probs


if __name__ == "__main__":
    for p in find()[:5]:
        print(f"\n[{p['total']}/35] {p['problem']}\n   fix: {p['fix_idea']}\n   evidence: {', '.join(p['evidence'][:2])}")
