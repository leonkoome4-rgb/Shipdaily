"""Automatic quality checks on a built site: does it work, fit a phone, and avoid the 'AI look'?

Returns a dict with issues (things to fix) and screenshots for the review and for Telegram.
"""
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

BANNED = ["empower", "seamless", "unlock", "revolution", "elevate", "supercharge", "effortless", "cutting-edge",
          "game-changer", "game changer", "leverage", "robust", "streamline", "in today's", "look no further",
          "say goodbye", "whether you're", "journey", "delve", "harness", "all-in-one", "next-level",
          "one-stop", "unleash"]
AI_PURPLES = ["#7c3aed", "#8b5cf6", "#6366f1", "#a855f7", "#9333ea", "#4f46e5", "#6d28d9", "#a78bfa", "#818cf8",
              "#c084fc", "#764ba2", "#667eea"]
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF]")


def static_checks(html):
    issues = []
    low = html.lower()
    visible = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", low)
    visible = re.sub(r"<[^>]+>", " ", visible)
    words = [w for w in BANNED if w in visible]
    if words:
        issues.append(f"Remove AI-sounding words from the text: {', '.join(words)}")
    if len(EMOJI.findall(re.sub(r"<[^>]+>", " ", html))) > 0:
        issues.append("Remove all emoji from the page")
    if low.count("gradient(") > 0:
        issues.append("Remove gradients (flat colours only)")
    purples = [p for p in AI_PURPLES if p in low]
    if purples:
        issues.append(f"Replace purple/indigo colours ({', '.join(purples)}) with the single non-purple accent")
    if re.search(r"<(script|link)[^>]+(src|href)=[\"']https?://", low):
        issues.append("Remove external scripts/stylesheets/fonts: everything must be inline and work offline")
    if "!" in re.sub(r"!important|<!doctype[^>]*>|<!--[\s\S]*?-->|!=", "", visible):
        issues.append("Remove exclamation marks from the interface text")
    if "backdrop-filter" in low:
        issues.append("Remove glass/blur effects (backdrop-filter)")
    return issues


PAGE_JS = """() => {
  const vw = innerWidth, out = {};
  out.overflow = document.documentElement.scrollWidth > vw + 1;
  const small = [...document.querySelectorAll('p,li,label,span,td,div')].filter(e => {
    const t = (e.childNodes[0] && e.childNodes[0].nodeType === 3) ? e.childNodes[0].textContent.trim() : '';
    return t.length > 12 && parseFloat(getComputedStyle(e).fontSize) < 13.5 && e.offsetParent;
  }).length;
  out.smallText = small;
  out.tinyTargets = [...document.querySelectorAll('button,a,input,select,textarea')].filter(e => {
    const r = e.getBoundingClientRect(); return e.offsetParent && r.height > 0 && r.height < 40 && e.type !== 'checkbox' && e.type !== 'radio';
  }).map(e => e.id || e.tagName.toLowerCase()).slice(0, 6);
  out.unlabeled = [...document.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(e =>
    !(e.id && document.querySelector('label[for="' + e.id + '"]')) && !e.closest('label') && !e.getAttribute('aria-label')
  ).map(e => e.id || e.name || e.tagName.toLowerCase());
  const h = document.querySelector('h1,h2');
  out.firstControlY = (() => { const c = document.querySelector('input,select,textarea,button');
    return c ? c.getBoundingClientRect().top + scrollY : 9999; })();
  out.centeredParas = [...document.querySelectorAll('p')].filter(p => getComputedStyle(p).textAlign === 'center' && p.textContent.length > 80).length;
  out.text = document.body.innerText.slice(0, 4000);
  return out;
}"""


def run_demo_dry(page, steps):
    """Do every step quickly (no filming). Returns problems found."""
    probs = []
    before = page.evaluate("document.body.innerText")
    for st in steps:
        do, sel = st.get("do"), st.get("sel") or st.get("to")
        try:
            if do in ("click", "type", "select") or (do == "scroll" and sel):
                loc = page.locator(sel).first
                loc.wait_for(state="attached", timeout=3000)
                loc.scroll_into_view_if_needed(timeout=3000)
                if do == "click":
                    loc.click(timeout=3000)
                elif do == "type":
                    loc.fill("", timeout=3000)
                    loc.type(st["text"], timeout=5000)
                elif do == "select":
                    loc.select_option(st["value"], timeout=3000)
            page.wait_for_timeout(120)
        except Exception as e:
            probs.append(f"Demo step {st} failed: {str(e).splitlines()[0][:160]}")
    after = page.evaluate("document.body.innerText")
    if not probs and before == after and any(s.get("do") in ("click", "type") for s in steps):
        probs.append("After the demo steps nothing on the page changed: the main action must visibly produce a result")
    return probs


def check_site(html_path: Path, steps, shots_dir: Path):
    html = html_path.read_text()
    issues = static_checks(html)
    shots_dir.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                            has_touch=True)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        external = []
        page.on("request", lambda r: external.append(r.url) if r.url.startswith("http") else None)
        page.goto(html_path.resolve().as_uri(), wait_until="load")
        page.wait_for_timeout(300)
        info = page.evaluate(PAGE_JS)
        page.screenshot(path=str(shots_dir / "first_screen.jpg"), type="jpeg", quality=85)
        issues += run_demo_dry(page, steps)
        page.wait_for_timeout(200)
        page.evaluate("window.scrollTo(0,0)")
        hgt = min(page.evaluate("document.documentElement.scrollHeight"), 1900)
        page.screenshot(path=str(shots_dir / "after_demo.jpg"), type="jpeg", quality=80, full_page=True,
                        clip={"x": 0, "y": 0, "width": 390, "height": hgt})
        b.close()
    if errors:
        issues.append(f"Fix JavaScript errors: {'; '.join(errors[:4])[:400]}")
    if external:
        issues.append(f"Page loads external resources ({external[0][:80]}); make it fully self-contained")
    if info["overflow"]:
        issues.append("Page scrolls sideways on a 390px phone: fix widths so nothing overflows")
    if info["smallText"] > 2:
        issues.append(f"{info['smallText']} text elements are smaller than 14px; body text must be 16px, notes at least 14px")
    if info["tinyTargets"]:
        issues.append(f"Tap targets under 44px tall: {', '.join(info['tinyTargets'])}")
    if info["unlabeled"]:
        issues.append(f"Inputs without a <label>: {', '.join(info['unlabeled'][:5])}")
    if info["firstControlY"] > 420:
        issues.append("The tool starts too far down; the first input must be visible on the first screen (top 400px)")
    if info["centeredParas"]:
        issues.append("Left-align paragraphs (no centred blocks of text)")
    return dict(issues=issues, text=info["text"], shots=[shots_dir / "first_screen.jpg", shots_dir / "after_demo.jpg"])
