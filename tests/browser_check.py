#!/usr/bin/env python3
"""Optional: use the page in a real browser. Needs Playwright and Chrome.

    python tests/browser_check.py                      the local page
    python tests/browser_check.py --url URL            a published copy
    python tests/browser_check.py --shots DIR          also save screenshots
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
FAILED = []

CONTRAST = """() => {
  const rgb = c => { const x = document.createElement('canvas').getContext('2d', {willReadFrequently: true}); x.fillStyle = c; x.fillRect(0,0,1,1); return [...x.getImageData(0,0,1,1).data] };
  const lum = c => { const f = v => { v /= 255; return v <= .03928 ? v/12.92 : ((v+.055)/1.055)**2.4 }; return .2126*f(c[0]) + .7152*f(c[1]) + .0722*f(c[2]) };
  const over = (a, b) => { const k = a[3]/255; return [0,1,2].map(i => a[i]*k + b[i]*(1-k)).concat(255) };
  const base = rgb(getComputedStyle(document.documentElement).getPropertyValue('--bg'));
  const bad = [];
  document.querySelectorAll('main *, .fbar *, footer *').forEach(e => {
    if (!e.offsetParent || ![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) return;
    const chain = []; for (let p = e; p; p = p.parentElement) chain.unshift(rgb(getComputedStyle(p).backgroundColor));
    const bg = chain.reduce((b, c) => c[3] ? over(c, b) : b, base), fg = over(rgb(getComputedStyle(e).color), bg);
    const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x), r = (a+.05)/(b+.05);
    if (r < 4.5) bad.push(e.textContent.trim().slice(0, 30) + ' ' + r.toFixed(2));
  });
  return bad }"""


def ok(name, good, detail=""):
    print(("PASS  " if good else "FAIL  ") + name + ("" if good else f": {detail}"))
    if not good:
        FAILED.append(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=(ROOT / "docs" / "index.html").as_uri())
    ap.add_argument("--shots", type=Path)
    a = ap.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for label, width, height in (("computer", 1366, 768), ("phone", 390, 844)):
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme)
                errors, outside = [], []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("request", lambda r: outside.append(r.url) if not r.url.startswith((a.url, "data:")) else None)
                page.goto(a.url)
                page.wait_for_timeout(1500)
                name = f"{label}, {theme}: "
                shown = lambda s: page.locator(f"#{s} li:visible").count()
                box = page.locator(".first").bounding_box()
                ok(name + "the first decision is on screen without scrolling", box["y"] + box["height"] <= height, box)
                ok(name + "nothing runs off the side", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                ok(name + "each list starts with five", (shown("stockouts"), shown("claims")) == (5, 5))
                if a.shots:
                    a.shots.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=a.shots / f"{label}-{theme}.png")
                    page.screenshot(path=a.shots / f"{label}-{theme}-full.png", full_page=True)
                for s in ("stockouts", "claims"):
                    page.click(f"#{s} .more")
                total = {s: page.locator(f"#{s} li").count() for s in ("stockouts", "claims")}
                ok(name + "show all shows all", all(shown(s) == n for s, n in total.items()))
                page.click("details.cd summary")
                ok(name + "data problems open", page.locator("details.cd li").first.is_visible())
                drafts = page.locator("details.ai").count()
                page.locator("#stockouts .ai summary").first.click()
                ok(name + "an explanation opens", drafts > 0 and page.locator(".ai .msg").first.is_visible(), drafts)
                page.evaluate("document.querySelectorAll('details.ai').forEach(d => d.open = true)")
                bad = page.evaluate(CONTRAST)
                ok(name + "all text is easy to read (4.5:1)", not bad, bad[:4])
                ok(name + "nothing runs off the side when opened up", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                regions = [r for r in page.locator("#region option").all_inner_texts() if r != "All regions"]
                seen = {s: 0 for s in total}
                for r in regions:
                    page.select_option("#region", r)
                    for s in total:
                        n = shown(s)
                        seen[s] += n
                        if str(n) != page.inner_text(f"#{s} .count") or (n == 0) != page.locator(f"#{s} .none").is_visible():
                            ok(name + f"{r} count is right", False)
                    first = page.locator(".sec li:visible .do").first
                    if first.count() and page.inner_text("#first-do") != first.inner_text():
                        ok(name + f"{r} first decision matches the list", False)
                ok(name + "the regions add up to the whole list", seen == total, (seen, total))
                page.select_option("#region", "")
                page.click("#theme")
                ok(name + "the theme button switches", page.evaluate("document.documentElement.dataset.theme") != theme)
                ok(name + "no errors, no outside requests", not errors and not outside, (errors, outside))
                page.close()
        browser.close()
    print(f"\n{len(FAILED)} failed" if FAILED else "\nAll browser checks passed.")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
