"""Step 2: build a one-page tool for a problem, then check and review it until it's good.

  python3 build.py --problem "Kenyan devs don't know what to charge freelance clients"
"""
import argparse
import json
import re
from pathlib import Path

import checks
import config as C
import llm

RULES = (C.ROOT / "design_rules.md").read_text()

SYSTEM = """You are a senior front-end developer in Nairobi who builds small, genuinely useful web tools for
other Kenyan developers. Your tools look hand-made and practical, never like an AI-generated landing page.
You follow the design rules exactly and write correct, working JavaScript."""

BUILD = """Build a single-page web tool that fixes this problem.

PROBLEM: {problem}
WHO HAS IT: {who}
EVIDENCE (a real complaint): "{quote}"
FIX IDEA: {fix}
{extra}
{rules}

Also write the demo script that will be filmed on a phone (390px wide) for a 15-25 second TikTok:
- 6 to 12 steps. Start with a caption that names the pain. Type realistic Kenyan example values,
  tap the main button, scroll to the result, caption what the result means. End with an empty caption.
- Step types: {{"do":"caption","text":"...","ms":1500}} (text <= 45 chars, no emoji),
  {{"do":"type","sel":"#id","text":"..."}}, {{"do":"click","sel":"#id"}}, {{"do":"select","sel":"#id","value":"..."}},
  {{"do":"scroll","to":"#id"}}, {{"do":"scroll","bottom":true}}, {{"do":"wait","ms":1000}}.
- Only use #ids that exist in your HTML.

Keep the page focused: under 600 lines. Reply in EXACTLY this format, nothing else:
```html
<!DOCTYPE html> ... the whole page ...
```
```json
{{"name": "short product name (2-3 words, not generic like 'DevTool')",
  "accent": "#hex of the accent colour you used",
  "hook": "the problem in <= 60 chars, as a developer would say it",
  "steps": [ ...demo steps... ],
  "post_caption": "TikTok/Reels caption, <= 150 chars, plain and specific, no emoji spam",
  "hashtags": ["#kenyandevs", "..."]}}
```"""

FIX = """Here is the current page and its demo script. Fix EVERY issue listed, keep everything that works,
and follow the design rules. Don't add new sections.

ISSUES TO FIX:
{issues}

{rules}

CURRENT HTML:
```html
{html}
```
CURRENT META:
```json
{meta}
```

Reply in the same format as before: one ```html block with the full page, then one ```json block with the
full meta (name, accent, hook, steps, post_caption, hashtags)."""

REVIEW = """You are a harsh design critic and a Kenyan developer. These are two phone screenshots of a small web tool
(first: the first screen; second: the page after using it). The tool is meant to fix: "{problem}".

Judge it like you'd judge something a friend built. Reply with JSON only:
{{"score": 0-10 (overall: would you share it? 7 = good enough to post, 9 = impressive),
  "looks_ai_generated": true/false (generic AI landing-page look: gradients, purple, emoji, hero banners,
      card grids, vague slogans, centred marketing copy),
  "ai_tells": ["specific things that make it look AI-made"],
  "useful": 0-10 (does it really solve the problem better than a Google search?),
  "must_fix": ["the most important concrete changes, max 5"]}}"""


def parse(text):
    """Find the page and the meta JSON however Claude wrapped them (fences, tags or nothing)."""
    m = re.search(r"<!DOCTYPE html[\s\S]*?</html>", text, re.I) or re.search(r"<html[\s\S]*?</html>", text, re.I)
    if not m:
        raise ValueError("no complete <html>...</html> page in the reply")
    html = m.group(0).strip()
    rest = text[m.end():]
    jm = re.search(r"```json\s*([\s\S]*?)```", rest)
    try:
        meta = llm.extract_json(jm.group(1) if jm else rest)
    except ValueError:
        raise ValueError("no meta JSON after the page")
    if not isinstance(meta, dict) or "steps" not in meta:
        raise ValueError("meta JSON has no demo steps")
    return html, meta


def generate(prompt, kind):
    for attempt in range(3):
        text = llm.ask(prompt, kind=kind, system=SYSTEM, max_tokens=24000, want_json=False)
        try:
            return parse(text)
        except ValueError as e:
            print(f"   reply malformed ({e}), retrying")
            prompt += ("\n\nYour last reply couldn't be read: " + str(e) + ". Put the full page first "
                       "(from <!DOCTYPE html> to </html>), then the ```json meta block. Keep the page under 600 lines.")
    raise RuntimeError("Claude didn't return a usable page 3 times in a row. "
                       "Its last reply is saved in the run folder as last_build.txt / last_fix.txt")


def review(problem, shots):
    return llm.ask(REVIEW.format(problem=problem), kind="review", images=[str(s) for s in shots], max_tokens=1500)


def build(problem, out_dir: Path, feedback=""):
    out_dir.mkdir(parents=True, exist_ok=True)
    C.DEBUG_DIR = out_dir
    extra = f"THE OWNER ASKED FOR THESE CHANGES: {feedback}\n" if feedback else ""
    print("🛠  Writing the site ...")
    html, meta = generate(BUILD.format(problem=problem["problem"], who=problem.get("who", "Kenyan developers"),
                                       quote=problem.get("quote", ""), fix=problem.get("fix_idea", ""),
                                       extra=extra, rules=RULES), "build")
    best = None
    for rnd in range(C.MAX_FIX_ROUNDS + 1):
        site = out_dir / "index.html"
        site.write_text(html)
        (out_dir / "meta.json").write_text(json.dumps(meta, indent=1))
        print(f"🔍 Checking (round {rnd + 1}) ...")
        res = checks.check_site(site, meta.get("steps", []), out_dir / "shots")
        rev = review(problem["problem"], res["shots"])
        score = float(rev.get("score", 0))
        issues = res["issues"] + [f"Reviewer: {x}" for x in rev.get("must_fix", [])]
        if rev.get("looks_ai_generated"):
            issues += [f"Looks AI-made: {x}" for x in rev.get("ai_tells", [])]
        good = score >= C.MIN_QUALITY and not rev.get("looks_ai_generated") and not res["issues"]
        print(f"   score {score}/10 | useful {rev.get('useful')}/10 | AI look: "
              f"{'yes' if rev.get('looks_ai_generated') else 'no'} | {len(res['issues'])} automatic issue(s)")
        if best is None or (score, -len(res["issues"])) >= (best["score"], -best["auto_issues"]):
            best = dict(html=html, meta=meta, score=score, review=rev, auto_issues=len(res["issues"]),
                        issues=issues)
        if good:
            break
        if rnd < C.MAX_FIX_ROUNDS:
            print(f"   fixing {len(issues)} issue(s) ...")
            html, meta = generate(FIX.format(issues="\n".join(f"- {i}" for i in issues), rules=RULES, html=html,
                                             meta=json.dumps(meta, indent=1)), "fix")
    # keep the best version, re-check it so screenshots match
    (out_dir / "index.html").write_text(best["html"])
    (out_dir / "meta.json").write_text(json.dumps(best["meta"], indent=1))
    checks.check_site(out_dir / "index.html", best["meta"].get("steps", []), out_dir / "shots")
    (out_dir / "review.json").write_text(json.dumps({k: best[k] for k in ("score", "review", "issues")}, indent=1))
    return best


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--problem", required=True)
    ap.add_argument("--out", default=str(C.RUNS / "manual"))
    a = ap.parse_args()
    b = build({"problem": a.problem, "fix_idea": "", "quote": ""}, Path(a.out))
    print(f"\nDone: {a.out}/index.html  score {b['score']}/10")
