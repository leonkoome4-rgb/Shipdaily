# Shipdaily

Finds real problems Kenyan developers complain about, builds a small one-page tool that fixes one,
asks you to approve it on Telegram, then makes a vertical demo video ready for TikTok, Shorts and Reels.

```
 search ──▶ score ──▶ build ──▶ check + review ──▶ you approve ──▶ film ──▶ video + caption
 Reddit      Claude     Claude    phone screenshots    ✅ 🔁 ❌         1080x1920
 StackOverflow          one file  auto design checks   (or type
 Hacker News                      Claude critic        feedback)
 GitHub, DEV.to                   fix loop (x2)
```

## Setup (once)
    cd ~/Project/shipdaily
    ./setup.sh

It copies your Claude key from `../forex-bot/.env`, installs everything and runs an offline self-test.

**Phone approvals (recommended):** make a bot with @BotFather in Telegram, put `TELEGRAM_TOKEN=...` in `.env`,
message your bot "hi", then run `python3 telegram.py setup`.
Without Telegram it asks you in Terminal instead.

**Reddit posts (optional, free):** Reddit blocks anonymous scripts. Go to reddit.com/prefs/apps →
"create another app" → pick **script**, name it shipdaily, redirect uri `http://localhost`. Copy the id
(under the app name) and the secret into `.env` as `REDDIT_CLIENT_ID=` and `REDDIT_CLIENT_SECRET=`.

**Live links (optional):** put a Vercel token in `.env` as `VERCEL_TOKEN=...`
(vercel.com → Account Settings → Tokens). Each site goes live at `https://shipdaily-<name>.vercel.app`.

## Use
    source .venv/bin/activate
    python3 run.py                       # full loop: search the internet, build the best problem
    python3 run.py --problem "..."       # skip the search, use your own problem
    python3 run.py --reuse               # use the last search's list (next problem not done yet)
    python3 run.py --film runs/<folder>  # re-film after you edit a site by hand
    python3 find.py                      # just search and show the top 5 problems

Each site gets its own folder in `runs/`:

| File | What |
|---|---|
| `index.html` | the site (one file, works offline) |
| `shots/` | phone screenshots used for the review |
| `review.json` | quality score, AI-look check, what was fixed |
| `video.mp4` + `video.cover.jpg` | the demo video and its cover |
| `post.txt` | caption and hashtags to paste |

## How quality is enforced
1. **Design rules** (`design_rules.md`): tool first, one accent colour (never purple), no gradients,
   no emoji, no marketing words, plain Kenyan-dev copy. Edit this file to change the house style.
2. **Automatic checks** (`checks.py`): JS errors, sideways scroll, small text, small buttons,
   unlabeled inputs, banned words, gradients, purple, external files, and that the demo actually works.
3. **Claude as critic**: looks at phone screenshots, scores 0–10, flags the "AI look".
4. **Fix loop**: anything failing goes back for up to 2 fixes; the best version is kept.
5. **You**: nothing is filmed until you tap Approve (or type what to change).

## Cost
Claude only: roughly $0.30–$0.80 per site, depending on fix rounds. Everything else is free.

## Test without spending anything
    SHIPDAILY_MOCK=1 python3 tests/test_offline.py
