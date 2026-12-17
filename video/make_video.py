"""Turn any website into a vertical demo video (1080x1920, 30 fps) for TikTok, YouTube Shorts and Instagram Reels.

  python3 make_video.py https://example.com --title "Kenyan devs undercharge" --name "RateCheck KE"
  python3 make_video.py sample_site/index.html --steps sample_steps.json --title "..." --name "..."

Without --steps it gives an automatic tour: scrolls the page and captions each section from its headings.
With --steps you script it (scroll / click / type / caption / wait). See sample_steps.json.

How it films: the page is shown in a phone-sized window, and every frame is taken one by one while the
page's clock is stepped 1/30 s at a time. So the video is perfectly smooth however slow the computer is.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

W, H = 1080, 1920            # output video
VW, VH = 432, 768            # phone viewport (CSS pixels), x2.5 = 1080x1920
DSF = W / VW
FPS = 30

OVERLAY_JS = r"""
() => {
  if (window.__demo) return;
  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483647';
  document.documentElement.appendChild(host);
  const root = host.attachShadow({mode: 'open'});
  root.innerHTML = `
    <style>
      .cap{position:absolute;left:6%;right:6%;bottom:9%;text-align:center;opacity:0}
      .cap span{display:inline-block;background:rgba(0,0,0,.88);color:#fff;font:800 21px/1.3 -apple-system,
        "Segoe UI",Roboto,sans-serif;padding:10px 16px;border-radius:14px;box-shadow:0 6px 24px rgba(0,0,0,.35)}
      .fin{position:absolute;width:38px;height:38px;margin:-19px 0 0 -19px;border-radius:50%;
        background:rgba(255,255,255,.55);border:3px solid rgba(0,0,0,.35);box-shadow:0 4px 14px rgba(0,0,0,.4);opacity:0}
      .rip{position:absolute;border-radius:50%;border:4px solid ACCENT;opacity:0}
      .bar{position:absolute;left:0;top:0;height:5px;background:ACCENT;width:0}
    </style>
    <div class="bar"></div><div class="rip"></div><div class="fin"></div><div class="cap"><span></span></div>`;
  const cap = root.querySelector('.cap'), span = cap.querySelector('span');
  const fin = root.querySelector('.fin'), rip = root.querySelector('.rip'), bar = root.querySelector('.bar');
  window.__demo = s => {
    if (s.y !== undefined) window.scrollTo(0, s.y);
    span.textContent = s.cap || ''; cap.style.opacity = s.cap ? s.capA : 0;
    cap.style.transform = `translateY(${(1 - s.capA) * 14}px)`;
    fin.style.opacity = s.finA; fin.style.left = s.fx + 'px'; fin.style.top = s.fy + 'px';
    fin.style.transform = `scale(${s.press ? 0.8 : 1})`;
    const r = 10 + s.rip * 46;
    rip.style.opacity = s.rip > 0 && s.rip < 1 ? 1 - s.rip : 0;
    rip.style.width = rip.style.height = 2 * r + 'px';
    rip.style.left = (s.fx - r) + 'px'; rip.style.top = (s.fy - r) + 'px';
    bar.style.width = (s.prog * 100) + '%';
  };
}
"""

CARD_HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{margin:0;box-sizing:border-box}
body{width:%(vw)dpx;height:%(vh)dpx;overflow:hidden;font-family:-apple-system,"Segoe UI",Roboto,sans-serif;
  background:radial-gradient(circle at 30%% 20%%,%(accent)s 0%%,#0b1020 70%%);color:#fff;display:flex;
  flex-direction:column;justify-content:center;padding:0 34px;--t:0}
.k{font-weight:800;font-size:15px;letter-spacing:.14em;text-transform:uppercase;color:rgba(255,255,255,.8);
  opacity:calc(min(1, var(--t) * 3));transform:translateY(calc((1 - min(1, var(--t) * 3)) * 18px))}
.h{font-weight:900;font-size:%(size)dpx;line-height:1.08;margin:16px 0 22px;
  opacity:calc(min(1, var(--t) * 3 - .4));transform:translateY(calc((1 - min(1, max(0, var(--t) * 3 - .4))) * 26px))}
.s{font-size:20px;font-weight:600;color:#cbd5e1;opacity:calc(min(1, var(--t) * 3 - 1))}
.pill{display:inline-block;margin-top:26px;background:%(accent)s;color:#04140d;font-weight:800;font-size:19px;
  padding:12px 20px;border-radius:999px;opacity:calc(min(1, var(--t) * 3 - 1.3));
  transform:scale(calc(.85 + .15 * min(1, max(0, var(--t) * 3 - 1.3))))}
</style></head><body><div class="k">%(kicker)s</div><div class="h">%(head)s</div>
<div class="s">%(sub)s</div><div><span class="pill">%(pill)s</span></div></body></html>"""


def ease(t):                                   # smooth start and stop
    return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


def esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Film:
    def __init__(self, page, frames_dir, total_hint):
        self.p, self.dir, self.n = page, frames_dir, 0
        self.cap, self.cap_age = "", 99
        self.fx, self.fy, self.finA, self.press, self.rip = VW / 2, VH + 60, 0.0, False, 0.0
        self.total_hint = total_hint

    # ---- one frame ----
    def shot(self, y=None, prog=True):
        self.p.clock.run_for(33 if self.n % 3 else 34)          # 33.33 ms per frame
        s = dict(cap=self.cap, capA=min(1.0, self.cap_age / 8), fx=self.fx, fy=self.fy, finA=self.finA,
                 press=self.press, rip=self.rip, prog=min(1.0, self.n / self.total_hint) if prog else 0)
        if y is not None:
            s["y"] = y
        self.p.evaluate("s => window.__demo && window.__demo(s)", s)
        self.p.screenshot(path=str(self.dir / f"{self.n:06d}.jpg"), type="jpeg", quality=88)
        self.n += 1
        self.cap_age += 1

    def ensure_overlay(self, accent):
        self.p.evaluate(OVERLAY_JS.replace("ACCENT", accent))

    def frames(self, ms):
        return max(1, round(ms * FPS / 1000))

    # ---- actions ----
    def hold(self, ms):
        for _ in range(self.frames(ms)):
            self.shot()

    def caption(self, text):
        self.cap, self.cap_age = text, 0

    def scroll_y(self):
        return self.p.evaluate("window.scrollY")

    def max_y(self):
        return self.p.evaluate("Math.max(0, document.documentElement.scrollHeight - innerHeight)")

    def scroll_to(self, target, ms=1200):
        y0, y1 = self.scroll_y(), max(0, min(target, self.max_y()))
        n = self.frames(ms * min(1.0, 0.35 + abs(y1 - y0) / 900))      # short scrolls are quicker
        for i in range(1, n + 1):
            self.shot(y=y0 + (y1 - y0) * ease(i / n))

    def element_box(self, sel):
        el = self.p.locator(sel).first
        el.wait_for(state="visible", timeout=8000)
        return el, el.bounding_box()

    def bring_into_view(self, sel):
        _, b = self.element_box(sel)
        if b["y"] < 90 or b["y"] + b["height"] > VH - 230:
            self.scroll_to(self.scroll_y() + b["y"] - VH * 0.3, 900)

    def tap(self, sel):
        self.bring_into_view(sel)
        el, b = self.element_box(sel)
        tx, ty = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        x0, y0 = (self.fx, self.fy) if self.finA > 0 else (VW * 0.75, VH + 40)
        n = self.frames(450)
        for i in range(1, n + 1):                                 # finger glides in
            k = ease(i / n)
            self.fx, self.fy, self.finA = x0 + (tx - x0) * k, y0 + (ty - y0) * k, min(1, self.finA + .25)
            self.shot()
        self.press = True
        el.click()
        for i in range(1, 12):                                     # ripple
            self.rip = i / 11
            if i == 5:
                self.press = False
            self.shot()
        self.rip = 0

    def type_text(self, sel, text):
        self.tap(sel)
        for ch in text:
            self.p.keyboard.type(ch)
            self.shot()
            self.shot()

    def finger_away(self):
        while self.finA > 0:
            self.finA = max(0, self.finA - .2)
            self.shot()


def run_steps(film, steps, accent):
    for st in steps:
        film.ensure_overlay(accent)
        do = st.get("do")
        if do == "caption":
            film.caption(st.get("text", ""))
            if st.get("ms"):
                film.hold(st["ms"])
        elif do == "wait":
            film.hold(st.get("ms", 1000))
        elif do == "scroll":
            if "to" in st:
                film.finger_away()
                _, b = film.element_box(st["to"])
                target = film.scroll_y() + b["y"] - st.get("offset", 110)
            else:
                target = film.scroll_y() + st.get("px", 600) if st.get("by") else st.get("px", 600)
            if st.get("bottom"):
                target = film.max_y()
            film.scroll_to(target, st.get("ms", 1200))
        elif do == "click":
            film.tap(st["sel"])
            film.hold(st.get("ms", 600))
        elif do == "type":
            film.type_text(st["sel"], st["text"])
            film.hold(st.get("ms", 300))
        elif do == "select":
            film.tap(st["sel"])
            film.p.locator(st["sel"]).first.select_option(st["value"])
            film.hold(st.get("ms", 500))
        elif do == "goto":
            film.p.goto(st["url"], wait_until="load")
            film.p.clock.run_for(1500)
            film.hold(st.get("ms", 800))
        else:
            print(f"  unknown step skipped: {st}")
    film.finger_away()


def auto_steps(page, title):
    """Automatic tour: caption from the first heading in view, scroll by ~70% of a screen at a time."""
    steps = [{"do": "caption", "text": title or "Here's how it works", "ms": 1500}]
    total = page.evaluate("document.documentElement.scrollHeight - innerHeight")
    heads = page.evaluate("""() => [...document.querySelectorAll('h1,h2,h3')]
        .map(h => ({y: h.getBoundingClientRect().top + scrollY, t: h.innerText.trim().replace(/\\s+/g,' ')}))
        .filter(h => h.t)""")
    y, used = 0, set()
    while y < total and len(steps) < 40:
        y = min(total, y + int(VH * 0.7))
        cap = next((h["t"] for h in heads if y - 50 <= h["y"] <= y + VH * 0.5 and h["t"] not in used), None)
        if cap:
            used.add(cap)
            steps.append({"do": "caption", "text": cap[:70]})
        steps += [{"do": "scroll", "px": y, "ms": 1100}, {"do": "wait", "ms": 900}]
    steps += [{"do": "caption", "text": ""}, {"do": "scroll", "px": 0, "ms": 1400}, {"do": "wait", "ms": 600}]
    return steps


def render_card(page, film, html, ms):
    page.set_content(html)
    n = film.frames(ms)
    for i in range(n):
        t = min(1.0, (i / n) * 1.6)                               # animate in during the first ~60%
        page.evaluate(f"document.body.style.setProperty('--t', {t:.4f})")
        page.screenshot(path=str(film.dir / f"{film.n:06d}.jpg"), type="jpeg", quality=88)
        film.n += 1


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
        if not exe:
            sys.exit("ffmpeg not found. Run:  pip install imageio-ffmpeg")
        return exe


def encode(frames_dir, out, music=None):
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(frames_dir / "%06d.jpg")]
    if music:
        cmd += ["-stream_loop", "-1", "-i", music]
    cmd += ["-vf", f"scale={W}:{H}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "19", "-r", str(FPS), "-movflags", "+faststart"]
    if music:
        n = len(list(frames_dir.glob("*.jpg")))
        dur = n / FPS
        cmd += ["-c:a", "aac", "-b:a", "160k", "-af", f"volume=0.6,afade=t=out:st={max(0, dur - 1.5):.2f}:d=1.5",
                "-shortest"]
    cmd.append(str(out))
    subprocess.run(cmd, check=True)


def make(url, out, title="", name="", steps=None, accent="#10b981", music=None, link="Link in bio",
         cards=True, host_label=None, quiet=False):
    """Film a site. steps: list of step dicts (None = automatic tour). Returns (mp4 path, cover path or None)."""
    log = (lambda *a: None) if quiet else print
    src = url
    if not re.match(r"^https?://|^file://", url):
        url = Path(url).resolve().as_uri()
    name = name or re.sub(r"^https?://(www\.)?", "", src).split("/")[0]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = Path(tempfile.mkdtemp(prefix="frames_"))
    cover = None
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=DSF,
                                  is_mobile=True, has_touch=True, locale="en-KE")
        page = ctx.new_page()
        page.clock.install()
        log(f"Opening {url} ...")
        page.goto(url, wait_until="load", timeout=60000)
        page.clock.run_for(2000)
        page.add_style_tag(content="html{scroll-behavior:auto!important}::-webkit-scrollbar{display:none}")
        steps = steps if steps else auto_steps(page, title)
        est = sum(s.get("ms", 1000) for s in steps) * FPS / 1000 + 60
        film = Film(page, frames, est)
        card = browser.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=DSF).new_page()
        if cards:
            log("Title card ...")
            size = 44 if len(title) < 40 else 36 if len(title) < 70 else 30
            render_card(card, film, CARD_HTML % dict(vw=VW, vh=VH, accent=accent, size=size,
                        kicker="The problem", head=esc(title or name), sub="So I built a fix.",
                        pill="Watch ↓"), 2600)
            cover = out.with_suffix(".cover.jpg")
            shutil.copy(frames / f"{film.n - 1:06d}.jpg", cover)
        log(f"Filming {len(steps)} steps ...")
        film.ensure_overlay(accent)
        film.hold(400)
        run_steps(film, steps, accent)
        film.hold(300)
        if cards:
            log("End card ...")
            host = host_label if host_label is not None else (
                re.sub(r"^https?://(www\.)?", "", src) if src.startswith("http") else "")
            render_card(card, film, CARD_HTML % dict(vw=VW, vh=VH, accent=accent, size=46, kicker="Try it free",
                        head=esc(name), sub=esc(host or "Built for Kenyan developers"), pill=esc(link)), 2400)
        browser.close()
    log(f"Encoding {film.n} frames ({film.n / FPS:.1f}s) ...")
    encode(frames, out, music)
    shutil.rmtree(frames, ignore_errors=True)
    return out, cover


def main():
    ap = argparse.ArgumentParser(description="Website -> vertical demo video")
    ap.add_argument("url", help="https://... or a local .html file")
    ap.add_argument("--title", default="", help="the problem, shown big on the first card")
    ap.add_argument("--name", default="", help="the product name, shown on the end card")
    ap.add_argument("--steps", help="JSON file with scripted steps (default: automatic tour)")
    ap.add_argument("--accent", default="#10b981", help="brand colour, e.g. #10b981")
    ap.add_argument("--music", help="optional mp3/m4a background track (use music you have rights to)")
    ap.add_argument("--link", default="Link in bio", help="text on the end card button")
    ap.add_argument("--out", help="output .mp4 (default: out/<name>.mp4)")
    ap.add_argument("--no-cards", action="store_true", help="skip the title and end cards")
    a = ap.parse_args()
    name = a.name or re.sub(r"^https?://(www\.)?", "", a.url).split("/")[0]
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "demo"
    out, cover = make(a.url, a.out or f"out/{slug}.mp4", a.title, name, json.load(open(a.steps)) if a.steps else None,
                      a.accent, a.music, a.link, not a.no_cards)
    print(f"✅ Saved {out}")
    if cover:
        print(f"   Cover image: {cover}")


if __name__ == "__main__":
    main()
