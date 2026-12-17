"""Offline tests: no API keys, no internet. Run:  SHIPDAILY_MOCK=1 python3 tests/test_offline.py"""
import json
import os
import shutil
import sys
from pathlib import Path

os.environ["SHIPDAILY_MOCK"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build      # noqa: E402
import checks     # noqa: E402
import config as C  # noqa: E402
import llm        # noqa: E402
import run        # noqa: E402
import telegram   # noqa: E402

ok = 0


def check(cond, msg):
    global ok
    assert cond, msg
    ok += 1
    print(f"  ✓ {msg}")


print("JSON parsing")
check(llm.extract_json('Sure! ```json\n{"a": "x}y", "b": [1,2]}\n``` done') == {"a": "x}y", "b": [1, 2]},
      "pulls JSON out of prose and code fences, even with braces inside strings")
check(llm.extract_json('[{"a":1}] trailing') == [{"a": 1}], "handles arrays")

print("Design checks")
bad = (ROOT / "tests" / "sample_site" / "index.html").read_text()
issues = checks.static_checks(bad)
check(any("gradient" in i for i in issues), "flags gradients on the old AI-looking sample")
issues = checks.static_checks("<html><body><h1>Unlock seamless payments 🚀!</h1><div style='color:#7c3aed'></div></body></html>")
check(any("AI-sounding" in i for i in issues), "flags banned words")
check(any("emoji" in i for i in issues), "flags emoji")
check(any("purple" in i for i in issues), "flags AI purple")
check(any("exclamation" in i for i in issues), "flags exclamation marks")

print("Build reply parsing")
html, meta = build.parse((ROOT / "tests" / "fixtures" / "build.txt").read_text())
check(html.startswith("<!DOCTYPE html>") and meta["name"] == "Rate Floor", "splits html and meta")
check(checks.static_checks(html) == [], "the good fixture passes every static design check")

print("Full pipeline (mock: no Claude, no internet, auto-approve)")
telegram.decide = lambda text, timeout_hours=12: ("approve", "")
shutil.rmtree(C.RUNS, ignore_errors=True)
C.RUNS.mkdir()
(C.DATA / "history.json").unlink(missing_ok=True)
sys.argv = ["run.py"]
run.main()
runs = list(C.RUNS.iterdir())
check(len(runs) == 1, f"one run folder created: {runs[0].name}")
r = runs[0]
for f in ("index.html", "meta.json", "review.json", "shots/first_screen.jpg", "shots/after_demo.jpg",
          "video.mp4", "video.cover.jpg", "post.txt"):
    check((r / f).exists() and (r / f).stat().st_size > 0, f"{f} written")
rev = json.loads((r / "review.json").read_text())
check(rev["score"] >= 7, f"quality score {rev['score']}/10 passes the bar")
check(json.loads((C.DATA / "history.json").read_text())[0]["id"] == "freelance-rate", "problem saved to history")

print("Reuse skips problems already done")
probs = [p for p in json.loads((C.DATA / "problems.json").read_text())
         if p["id"] not in {h["id"] for h in run.find.history()}]
check(probs and probs[0]["id"] == "daraja-callback", "next problem offered is the second one")

print(f"\nAll {ok} checks passed ✅")
