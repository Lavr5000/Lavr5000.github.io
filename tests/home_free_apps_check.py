#!/usr/bin/env python
"""Home page: the free apps strip over the hero (PO 06.12 §2.8, R1-53; 07.12 Р-1-А).

    python tests/home_free_apps_check.py [--shots DIR] [--offline]

Serves the working tree (helpers of tests/v2_gate.py), opens / headless and measures bounding boxes:

  * aside[data-free-apps] is the first block of <main>, before the scene with the hero;
  * text «Бесплатно: приложения, которые сделали ИИ-агенты» and «Этот сайт тоже целиком сделан агентом»;
  * Transkribator «Скачать для Windows» -> https://github.com/Lavr5000/Transkribator-releases/releases/latest,
    Apartment Auditor «Открыть в RuStore» -> the RuStore card; both open in a new tab (noopener);
  * height of the strip <= 220 px at 390x844;
  * at 1440x900 the three tariff tiles of the hero ([data-hero-tariffs]) and their buttons lie inside the first screen;
  * no horizontal overflow at 390; no console error / page exception;
  * online (default): GitHub latest release of Transkribator has a Windows asset — an .exe or a win64 .zip
    (the release ships Transkribator.exe inside Transkribator-vX-win64.zip). --offline skips this network check.
Last line: FREEAPPS status=ok|fail checks=<n>/<n>
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v2_gate import Served, settle, block_metrika  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

TRANS = "https://github.com/Lavr5000/Transkribator-releases/releases/latest"
TRANS_API = "https://api.github.com/repos/Lavr5000/Transkribator-releases/releases/latest"
RUSTORE = "https://www.rustore.ru/catalog/app/com.lavr5000xxx.apartmentauditor"
MAX_H_390 = 220

RESULTS: list[tuple[bool, str]] = []
INFO: list[str] = []


def check(ok: bool, name: str) -> bool:
    RESULTS.append((bool(ok), name))
    return bool(ok)


def open_home(browser, served, w, h):
    ctx = browser.new_context(viewport={"width": w, "height": h}, reduced_motion="reduce")
    block_metrika(ctx)
    ctx.route("https://api.ai-vibes.ru/**", lambda r, q: r.fulfill(status=200, content_type="application/json", body="{}"))
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))

    def on_console(m):
        url = (m.location or {}).get("url", "") or ""
        if m.type == "error" and not ("yandex" in m.text or "yandex" in url or "api.ai-vibes.ru" in m.text):
            errors.append(m.text)
    page.on("console", on_console)
    page.goto(served.base + "/")
    settle(page, 900)
    return ctx, page, errors


def run(browser, served, shots):
    # 390: content, links, height
    ctx, page, errors = open_home(browser, served, 390, 844)
    strip = page.locator("aside[data-free-apps]")
    check(strip.count() == 1, "strip present")
    first = page.evaluate("(() => { const m = document.querySelector('main'); const c = m && m.firstElementChild;"
                          " return c ? c.matches('aside[data-free-apps]') : false; })()")
    check(first, "strip is the first block of <main> (over the hero)")
    text = " ".join(strip.inner_text().split())
    check("Бесплатно: приложения, которые сделали ИИ-агенты" in text, "text: free apps line")
    check("Этот сайт тоже целиком сделан агентом" in text, "text: «Этот сайт тоже целиком сделан агентом»")
    tr = strip.locator('a[data-free-app="transkribator"]')
    aa = strip.locator('a[data-free-app="apartment-auditor"]')
    check(tr.count() == 1 and tr.inner_text().strip() == "Скачать для Windows", "Transkribator: «Скачать для Windows»")
    check(tr.get_attribute("href") == TRANS, f"Transkribator: link ({tr.get_attribute('href')})")
    check(aa.count() == 1 and aa.inner_text().strip() == "Открыть в RuStore", "Apartment Auditor: «Открыть в RuStore»")
    check(aa.get_attribute("href") == RUSTORE, f"Apartment Auditor: link ({aa.get_attribute('href')})")
    for a, n in ((tr, "Transkribator"), (aa, "Apartment Auditor")):
        check(a.get_attribute("target") == "_blank" and "noopener" in (a.get_attribute("rel") or ""), f"{n}: new tab, noopener")
    check("Transkribator" in text and "Apartment Auditor" in text, "both app names")
    box = strip.bounding_box() or {"height": 9999}
    INFO.append(f"strip height at 390: {box['height']:.0f} px")
    check(box["height"] <= MAX_H_390, f"strip <= {MAX_H_390} px at 390 ({box['height']:.0f})")
    over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check(over <= 0, f"no horizontal overflow at 390 ({over})")
    if shots:
        page.screenshot(path=str(shots / "home-390.png"))
    check(not errors, f"390: console/page errors {errors[:2]}")
    ctx.close()

    # 1440: tariffs stay in the first screen
    ctx, page, errors = open_home(browser, served, 1440, 900)
    tiles = page.locator("[data-hero-tariffs] .h4-tile")
    check(tiles.count() == 3, f"1440: three hero tariff tiles ({tiles.count()})")
    bottoms = page.evaluate("Array.from(document.querySelectorAll('[data-hero-tariffs] .h4-tile .btn-pay'))"
                            ".map(b => b.getBoundingClientRect().bottom)")
    INFO.append(f"1440: tariff buttons bottom {[round(b) for b in bottoms]} px of 900")
    check(bottoms and max(bottoms) <= 900, f"1440: tariff buttons inside the first screen ({[round(b) for b in bottoms]})")
    sbox = page.locator("aside[data-free-apps]").bounding_box() or {"height": 9999}
    INFO.append(f"strip height at 1440: {sbox['height']:.0f} px")
    if shots:
        page.screenshot(path=str(shots / "home-1440.png"))
    check(not errors, f"1440: console/page errors {errors[:2]}")
    ctx.close()


def github_latest() -> None:
    try:
        req = urllib.request.Request(TRANS_API, headers={"Accept": "application/vnd.github+json", "User-Agent": "site-check"})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)
    except Exception as e:  # noqa: BLE001
        check(False, f"GitHub latest reachable ({e})")
        return
    names = [a.get("name", "") for a in d.get("assets", [])]
    INFO.append(f"GitHub latest {d.get('tag_name')}: {names}")
    win = [n for n in names if n.lower().endswith(".exe") or (n.lower().endswith(".zip") and "win" in n.lower())]
    check(bool(win), f"GitHub latest has a Windows asset (.exe or win64 .zip): {names}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default=None)
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    with Served(None) as served:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run(browser, served, shots)
            browser.close()
    if not args.offline:
        github_latest()
    for line in INFO:
        print(f"INFO {line}")
    ok = sum(1 for r, _ in RESULTS if r)
    for r, name in RESULTS:
        if not r:
            print(f"FAIL {name}")
    print(f"FREEAPPS status={'ok' if ok == len(RESULTS) else 'fail'} checks={ok}/{len(RESULTS)}")
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
