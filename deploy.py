"""Step 3 (optional): put the site online on Vercel so you can open it on your phone and share it.

Needs VERCEL_TOKEN in .env (vercel.com → Account Settings → Tokens → Create). Free Hobby plan is enough.
Each site becomes its own project: https://shipdaily-<name>.vercel.app
"""
import json
import time
import urllib.request

import config as C

API = "https://api.vercel.com"


def _req(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {C.VERCEL_TOKEN}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def deploy(html_path, slug):
    """Returns the public URL, or None if Vercel isn't set up or fails."""
    if not C.VERCEL_TOKEN or C.MOCK:
        return None
    name = f"shipdaily-{slug}"[:52].strip("-")
    try:
        d = _req("POST", "/v13/deployments?skipAutoDetectionConfirmation=1", {
            "name": name, "target": "production",                 # production URLs are public (previews need login)
            "files": [{"file": "index.html", "data": html_path.read_text()}],
            "projectSettings": {"framework": None, "buildCommand": None, "outputDirectory": None}})
        for _ in range(40):                                       # wait until it's live (usually < 20 s)
            d = _req("GET", f"/v13/deployments/{d['id']}")
            if d.get("readyState") in ("READY", "ERROR", "CANCELED"):
                break
            time.sleep(3)
        if d.get("readyState") != "READY":
            print(f"  Vercel deploy ended as {d.get('readyState')}")
            return None
        alias = (d.get("alias") or [f"{name}.vercel.app"])[0]
        return f"https://{alias}"
    except Exception as e:
        print(f"  Vercel deploy failed ({e}); continuing without a live link")
        return None
