"""Shipdaily: find a real problem Kenyan devs have → build a one-page fix → you approve → demo video.

  python3 run.py                       full loop (search the internet first)
  python3 run.py --problem "..."       skip the search, use your own problem
  python3 run.py --reuse               use the problems from the last search (no new search)
  python3 run.py --film runs/<folder>  re-film an approved site (e.g. after editing index.html by hand)

Everything for one site lands in runs/<date>-<name>/ :
  index.html  meta.json  review.json  shots/  video.mp4  video.cover.jpg  post.txt
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import build
import config as C
import deploy
import find
import llm
import telegram as tg

sys.path.insert(0, str(C.ROOT / "video"))
from make_video import make  # noqa: E402

MAX_REBUILDS = 3
MAX_PROBLEMS = 3            # if you skip a problem, try the next best one, up to this many


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "site"


def approval_text(p, best, url, run_dir):
    rev = best["review"]
    ev = "\n".join(f"• {u}" for u in p.get("evidence", [])[:3]) or "• (your own problem)"
    where = url or f"Local file: {run_dir / 'index.html'}"
    return (f"🧩 NEW SITE: {best['meta'].get('name', '')}\n\n"
            f"Problem: {p['problem']}\n"
            + (f"Someone said: \"{p['quote']}\"\n" if p.get("quote") else "")
            + f"\nEvidence:\n{ev}\n\n"
            f"Quality: {best['score']:.0f}/10 · useful {rev.get('useful', '?')}/10 · "
            f"AI look: {'⚠️ yes' if rev.get('looks_ai_generated') else 'no'}\n"
            f"Open it: {where}\n\nApprove to make the video?")


def film(run_dir: Path, url=None):
    meta = json.loads((run_dir / "meta.json").read_text())
    print("🎬 Filming the demo video ...")
    host = re.sub(r"^https?://", "", url) if url else "Link in bio"
    video, cover = make(str(run_dir / "index.html"), run_dir / "video.mp4", title=meta.get("hook", ""),
                        name=meta.get("name", ""), steps=meta.get("steps") or None,
                        accent=meta.get("accent") or C.ACCENT or "#0f766e", host_label=host, quiet=True)
    tags = " ".join(meta.get("hashtags", [])[:6])
    post = f"{meta.get('post_caption', '')}\n\n{('Try it: ' + url) if url else 'Link in bio'}\n\n{tags}".strip()
    (run_dir / "post.txt").write_text(post)
    return video, cover, post


def handle(p, run_dir):
    """Build → (deploy) → ask. Returns 'approve' with url, or 'skip'."""
    feedback = ""
    for attempt in range(MAX_REBUILDS):
        best = build.build(p, run_dir, feedback)
        url = deploy.deploy(run_dir / "index.html", slugify(best["meta"].get("name", p["id"])))
        for shot, cap in ((run_dir / "shots" / "first_screen.jpg", "First screen"),
                          (run_dir / "shots" / "after_demo.jpg", "After using it")):
            tg.send_file(shot, cap, "photo")
        choice, fb = tg.decide(approval_text(p, best, url, run_dir))
        if choice == "approve":
            return "approve", url
        if choice == "rebuild" and attempt < MAX_REBUILDS - 1:
            feedback = fb or "Make it clearly better: simpler, more useful, less generic."
            tg.send(f"🔁 Rebuilding with: {feedback}")
            continue
        return "skip", None
    return "skip", None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--problem", help="use this problem instead of searching")
    ap.add_argument("--reuse", action="store_true", help="reuse data/problems.json from the last search")
    ap.add_argument("--film", help="re-film an existing run folder")
    a = ap.parse_args()

    if a.film:
        video, cover, post = film(Path(a.film))
        print(f"✅ {video}")
        return

    if a.problem:
        problems = [dict(id=slugify(a.problem), problem=a.problem, who="Kenyan developers", quote="",
                         evidence=[], fix_idea="")]
    elif a.reuse and (C.DATA / "problems.json").exists():
        done = {h["id"] for h in find.history()}
        problems = [p for p in json.loads((C.DATA / "problems.json").read_text()) if p["id"] not in done]
    else:
        problems = find.find()
    if not problems:
        raise SystemExit("No problems to work on.")

    tg.send("🔎 Shipdaily found these problems:\n\n" + "\n".join(
        f"{i + 1}. {p['problem']}" + (f" ({p.get('total')}/35)" if p.get("total") else "")
        for i, p in enumerate(problems[:5])) + "\n\nBuilding the top one now.")

    for p in problems[:MAX_PROBLEMS]:
        run_dir = C.RUNS / f"{date.today()}-{slugify(p.get('id') or p['problem'])}"
        print(f"\n━━━ {p['problem']}")
        choice, url = handle(p, run_dir)
        find.remember(p)                                  # don't offer it again, approved or not
        if choice != "approve":
            tg.send("⏭  Skipped. Trying the next problem ...")
            continue
        video, cover, post = film(run_dir, url)
        tg.send_file(video, "Your demo video, ready to post", "video")
        if cover:
            tg.send_file(cover, "Cover image", "photo")
        tg.send(f"📝 Caption to paste:\n\n{post}")
        print(f"\n✅ Done: {run_dir}\n   video: {video}\n   Claude cost this run: about ${llm.cost_estimate():.2f}")
        return
    print("No site approved this time.")


if __name__ == "__main__":
    main()
