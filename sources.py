"""Free places where Kenyan developers talk about their problems. No API keys needed.

Each source returns a list of posts: {source, title, text, url, votes, comments}.
A source that fails (rate limit, offline) is skipped, never fatal.
"""
import html
import json
import re
import time
import urllib.parse
import urllib.request

import config as C

UA = "Shipdaily/1.0 (personal research script by a Kenyan student developer)"

REDDIT = [
    ("Kenya", "developer OR programmer OR software"),
    ("Kenya", "freelance OR upwork OR remote job"),
    ("Kenya", "M-Pesa API OR Daraja OR paybill integration"),
    ("Kenya", "KRA OR eCitizen OR eTIMS developer"),
    ("nairobi", "developer OR tech job OR coding"),
    ("learnprogramming", "Kenya"),
    ("cscareerquestions", "Kenya OR Nairobi"),
    ("webdev", "Kenya OR M-Pesa"),
]
STACKOVERFLOW_TAGS = ["mpesa", "daraja", "safaricom"]
STACKOVERFLOW_QUERIES = ["mpesa stk push", "daraja api", "kenya"]
HN = ["Kenya developer", "Nairobi software", "M-Pesa API", "African developers payment"]
DEVTO_TAGS = ["kenya", "mpesa", "nairobi", "africa"]
GITHUB = ["daraja api is:issue", "mpesa stk push is:issue", "etims kra is:issue", "safaricom api is:issue"]


def _get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _clean(s, n=700):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


_reddit_token = None


def _reddit_oauth():
    """Free Reddit 'script' app (reddit.com/prefs/apps) -> app-only token. Reddit blocks anonymous JSON."""
    global _reddit_token
    if _reddit_token is None:
        import base64
        auth = base64.b64encode(f"{C.REDDIT_CLIENT_ID}:{C.REDDIT_CLIENT_SECRET}".encode()).decode()
        req = urllib.request.Request("https://www.reddit.com/api/v1/access_token",
                                     data=b"grant_type=client_credentials",
                                     headers={"User-Agent": UA, "Authorization": f"Basic {auth}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            _reddit_token = json.loads(r.read())["access_token"]
    return _reddit_token


def _reddit_rss(sub, q):
    """Fallback without an app: the public search RSS feed (sometimes allowed when JSON is blocked)."""
    import xml.etree.ElementTree as ET
    url = (f"https://www.reddit.com/r/{sub}/search.rss?" +
           urllib.parse.urlencode({"q": q, "restrict_sr": 1, "sort": "new", "t": "year", "limit": 25}))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        root = ET.fromstring(r.read())
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        link = e.find("a:link", ns)
        out.append(dict(source=f"reddit r/{sub}", title=(e.findtext("a:title", "", ns) or "").strip(),
                        text=_clean(e.findtext("a:content", "", ns)), url=link.get("href") if link is not None else "",
                        votes=0, comments=0))
    return out


def reddit():
    out = []
    use_oauth = bool(C.REDDIT_CLIENT_ID and C.REDDIT_CLIENT_SECRET)
    for sub, q in REDDIT:
        try:
            if use_oauth:
                url = (f"https://oauth.reddit.com/r/{sub}/search?" +
                       urllib.parse.urlencode({"q": q, "restrict_sr": 1, "sort": "new", "t": "year", "limit": 25}))
                for c in _get(url, {"Authorization": f"Bearer {_reddit_oauth()}"})["data"]["children"]:
                    d = c["data"]
                    out.append(dict(source=f"reddit r/{sub}", title=d.get("title", ""), text=_clean(d.get("selftext")),
                                    url="https://www.reddit.com" + d.get("permalink", ""),
                                    votes=d.get("score", 0), comments=d.get("num_comments", 0)))
            else:
                out += _reddit_rss(sub, q)
            time.sleep(2)                                   # be polite: Reddit rate-limits fast
        except Exception as e:
            if not use_oauth and "403" in str(e):
                print("   Reddit blocks anonymous access. For Reddit posts, add a free Reddit app key to .env "
                      "(see README). Skipping Reddit this time.")
                return out
            print(f"   reddit r/{sub}: skipped ({e})")
    return out


def devto():
    """DEV.to articles tagged with Kenyan / African dev topics (free public API, no key)."""
    out = []
    for tag in DEVTO_TAGS:
        try:
            for a in _get("https://dev.to/api/articles?" + urllib.parse.urlencode({"tag": tag, "per_page": 30})):
                out.append(dict(source=f"dev.to #{tag}", title=a.get("title", ""), text=_clean(a.get("description")),
                                url=a.get("url", ""), votes=a.get("positive_reactions_count", 0),
                                comments=a.get("comments_count", 0)))
        except Exception as e:
            print(f"   dev.to #{tag}: skipped ({e})")
    return out


def stackoverflow():
    out, seen = [], set()
    calls = [{"tagged": t} for t in STACKOVERFLOW_TAGS] + [{"q": q} for q in STACKOVERFLOW_QUERIES]
    for extra in calls:
        try:
            params = {"site": "stackoverflow", "sort": "creation", "order": "desc", "pagesize": 30,
                      "filter": "withbody", **extra}
            for it in _get("https://api.stackexchange.com/2.3/search/advanced?" + urllib.parse.urlencode(params))["items"]:
                if it["question_id"] in seen:
                    continue
                seen.add(it["question_id"])
                out.append(dict(source="stackoverflow", title=html.unescape(it["title"]), text=_clean(it.get("body")),
                                url=it["link"], votes=it.get("score", 0), comments=it.get("answer_count", 0),
                                unanswered=not it.get("is_answered")))
        except Exception as e:
            print(f"   stackoverflow {extra}: skipped ({e})")
    return out


def hackernews():
    out = []
    for q in HN:
        try:
            r = _get("https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(
                {"query": q, "tags": "(story,comment)", "hitsPerPage": 20}))
            for h in r["hits"]:
                out.append(dict(source="hackernews", title=h.get("title") or h.get("story_title") or "",
                                text=_clean(h.get("comment_text") or h.get("story_text")),
                                url=f"https://news.ycombinator.com/item?id={h['objectID']}",
                                votes=h.get("points") or 0, comments=h.get("num_comments") or 0))
        except Exception as e:
            print(f"   hackernews '{q}': skipped ({e})")
    return out


def github():
    out = []
    headers = {"Accept": "application/vnd.github+json"}
    if C.GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {C.GITHUB_TOKEN}"
    for q in GITHUB:
        try:
            r = _get("https://api.github.com/search/issues?" + urllib.parse.urlencode(
                {"q": q, "sort": "reactions", "order": "desc", "per_page": 20}), headers)
            for it in r["items"]:
                out.append(dict(source="github issues", title=it["title"], text=_clean(it.get("body")),
                                url=it["html_url"], votes=it.get("reactions", {}).get("total_count", 0),
                                comments=it.get("comments", 0)))
            time.sleep(1)
        except Exception as e:
            print(f"   github '{q}': skipped ({e})")
    return out


def gather():
    if C.MOCK:
        return json.loads((C.ROOT / "tests" / "fixtures" / "posts.json").read_text())
    posts = []
    for name, fn in (("Reddit", reddit), ("Stack Overflow", stackoverflow), ("Hacker News", hackernews),
                     ("GitHub", github), ("DEV.to", devto)):
        print(f"  searching {name} ...")
        got = fn()
        print(f"   → {len(got)} posts")
        posts += got
    seen, uniq = set(), []
    for p in posts:                                         # drop duplicates and empty posts
        key = p["url"]
        if key not in seen and (p["title"] or p["text"]):
            seen.add(key)
            uniq.append(p)
    return uniq
