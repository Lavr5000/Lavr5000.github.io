#!/usr/bin/env python
"""G-F3: local UAT of the home page in a real browser (Playwright), on stand-in answers of the backend.

    python tools/gates/universal_uat_gate.py [--out DIR]     # default DIR: plans/aivibes-universal-agents-2026-12-06/out/uat

Checked: widths 375/768/1440 have no horizontal scroll and no console errors; the three demos open and close (Esc, the button),
step through the six frames, load every frame; the consent ticks block the payment (no request without all three); /?product=<id>
opens the dialog of the product (a closed product shows its request dialog); the test link /?product=&tp=: kind «price» shows the
sum from the answer (100 ₽) and goes to the bank, kind «comp» ends on the screen «Заказ оформлен» with the link to the bot, a refused
token is an explicit error without a second request at the catalog price; a test link of one product does not open another;
inventory of every image of the page (og:image too) with the mark «нет людей и чужих данных».
Stand-in answers (the backend of the stream is built in parallel; contract of webintake/app.py, July-December build):
  POST /api/orders          {payment_url, amount}  |  tp: {payment_url, amount: 10000}  |  comp: {payment_required: false, amount: 0, bot_link, code, order_number}
  403 {error_code: "bad_test_token"}.
Screens go to DIR: home-375/768/1440.png (full page), demo-<product>-<NN>-1440.png (all frames), demo-<product>-01-375.png, dialogs.
Last line: G-F3 status=ok|fail checks=N failed=F screens=S.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _site import ROOT, Served, block_metrika  # noqa: E402

DEFAULT_OUT = Path.home() / ".claude" / "plans" / "aivibes-universal-agents-2026-12-06" / "out" / "uat"
API = "https://api.ai-vibes.ru"
BANK = "https://securepay.tinkoff.ru/mock-pay"
BOT = "https://max.ru/id0000000000_bot?start=MOCKTOKEN"
CODE = "ABCD-EFGH-JKMN"
EMAIL, CONTACT = "uat@example.com", "@uat_test"

# the inventory of images: pattern -> the mark «нет людей и чужих данных» (a human wrote it after looking at the file)
INVENTORY = [
    (r"/assets/scene/gorodmost_(before|after)_(pc|tel)\.(jpg|webp)", "аэроснимок города и моста; людей и текста нет; подписей места нет"),
    (r"/assets/demo/start-0[1-6](_720)?\.webp", "ноутбук и телефон на столе; людей нет; данные вымышленные (счёт, ООО «Северный камень»)"),
    (r"/assets/demo/(vip|max)-0[1-6](_720)?\.webp", "рука с телефоном без лица (не опознаётся); переписка и данные вымышленные"),
    (r"/assets/og-setup-1200x630\.jpg", "типографская карточка: заголовок и цены, нарисована кодом; людей нет"),
    (r"/(favicon|apple-touch-icon)", "знак AI Vibes; людей нет"),
]
INV = [(re.compile(p), m) for p, m in INVENTORY]

state = {"posts": [], "mode": "ordinary", "amount": 10000, "bank_hits": 0}


def mock_api(page) -> None:
    cors = {"access-control-allow-origin": "*", "access-control-allow-headers": "*", "access-control-allow-methods": "GET,POST,OPTIONS"}

    def handler(route):
        req = route.request
        if req.method == "OPTIONS":
            return route.fulfill(status=204, headers=cors)
        if req.method == "POST" and req.url.endswith("/api/orders"):
            body = json.loads(req.post_data or "{}")
            state["posts"].append(body)
            m = state["mode"]
            if m == "bad":
                return route.fulfill(status=403, headers=cors, content_type="application/json",
                                     body=json.dumps({"error_code": "bad_test_token", "message": "Тестовая ссылка недействительна."}))
            if m == "comp":
                return route.fulfill(status=200, headers=cors, content_type="application/json", body=json.dumps(
                    {"order_id": "3f2a9c1b-7d4e-4a1b-9c2d-5e6f7a8b9c0d", "order_number": "AV-3F2A9C1B", "payment_required": False, "test": True,
                     "amount": 0, "bot_link": BOT, "bot_name": "Помощник: подключение", "code": CODE}))
            amount = state["amount"] if body.get("tp") else {"setup-start": 2500000, "setup-max-agent": 3000000, "setup-vip": 4500000}.get(body.get("product"), 0)
            return route.fulfill(status=200, headers=cors, content_type="application/json", body=json.dumps({"payment_url": BANK, "amount": amount, "order_number": "AV-3F2A9C1B"}))
        return route.fulfill(status=404, headers=cors, content_type="application/json", body="{}")

    page.route(API + "/**", handler)

    def bank(route):
        state["bank_hits"] += 1
        route.fulfill(status=200, content_type="text/html", body="<!doctype html><title>bank</title><p>bank stand-in</p>")
    page.route("https://securepay.tinkoff.ru/**", bank)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    root = Path(args.root)

    from playwright.sync_api import sync_playwright

    checks: list[tuple[str, bool, str]] = []
    screens = [0]
    images_seen: set[str] = set()

    def chk(name: str, ok: bool, detail: str = ""):
        checks.append((name, bool(ok), detail))

    def shot(page, name: str, **kw):
        page.screenshot(path=str(out / name), **kw)
        screens[0] += 1

    with Served(root) as base, sync_playwright() as pw:
        br = pw.chromium.launch()

        def new_page(w: int, h: int, url: str, *, mode: str = "ordinary"):
            ctx = br.new_context(viewport={"width": w, "height": h}, service_workers="block")
            pg = ctx.new_page()
            errors: list[str] = []
            pg.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
            pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            pg.on("response", lambda r: errors.append(f"http {r.status} {r.url}") if r.status >= 400 and r.url.startswith(base) else None)
            block_metrika(pg)
            mock_api(pg)
            state.update(posts=[], mode=mode, bank_hits=0)
            pg.goto(base + url, wait_until="load")
            pg.wait_for_timeout(400)
            return ctx, pg, errors

        def collect_images(pg):
            for u in pg.evaluate("""() => {
                const o = new Set();
                for (const i of document.querySelectorAll('img')) { if (i.currentSrc) o.add(i.currentSrc); if (i.getAttribute('src')) o.add(new URL(i.getAttribute('src'), location.href).href); }
                for (const s of document.querySelectorAll('source[srcset]')) for (const p of s.getAttribute('srcset').split(',')) o.add(new URL(p.trim().split(' ')[0], location.href).href);
                for (const m of document.querySelectorAll('meta[property="og:image"],meta[name="twitter:image"]')) o.add(m.content);
                for (const l of document.querySelectorAll('link[rel~="icon"],link[rel="apple-touch-icon"]')) o.add(new URL(l.getAttribute('href'), location.href).href);
                return Array.from(o);
            }"""):
                images_seen.add(re.sub(r"^https?://[^/]+", "", u).split("?")[0])

        # ---- 1. widths: no horizontal scroll, a clean console, screens
        for w, h in ((375, 812), (768, 1024), (1440, 900)):
            ctx, pg, errors = new_page(w, h, "/")
            dims = pg.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
            chk(f"{w}: no horizontal scroll", dims[0] <= dims[1], str(dims))
            chk(f"{w}: console and requests clean", not errors, "; ".join(errors[:3]))
            tiles = pg.locator("#hero [data-product]").count()
            chk(f"{w}: three tiles in the hero", tiles == 3, str(tiles))
            collect_images(pg)
            if w in (375, 768, 1440):
                shot(pg, f"home-{w}.png", full_page=True)
            ctx.close()

        # ---- 2. the three demos
        for w, h in ((1440, 900), (375, 812)):
            ctx, pg, errors = new_page(w, h, "/")
            for prod in ("start", "max", "vip"):
                btn = pg.locator(f'#tarify button[data-demo="{prod}"]')
                chk(f"{w} demo {prod}: button visible", btn.count() == 1 and btn.is_visible(), str(btn.count()))
                btn.scroll_into_view_if_needed()
                btn.click()
                pg.wait_for_selector(".agd:not([hidden])", timeout=3000)
                chk(f"{w} demo {prod}: opens", pg.locator(".agd").is_visible())
                pg.click("#agd-play")   # pause: the frames are taken by hand
                n = pg.locator(".agd-step").count()
                chk(f"{w} demo {prod}: six steps", n == 6, str(n))
                frames = range(6) if w == 1440 else range(1)
                bad_img = []
                for i in frames:
                    pg.locator(".agd-step-btn").nth(i).click()
                    pg.wait_for_function("() => { const i = document.getElementById('agd-img'); return i && i.complete && i.naturalWidth > 0; }", timeout=5000)
                    ok = pg.evaluate("() => { const i = document.getElementById('agd-img'); return i.complete && i.naturalWidth > 0; }")
                    src = pg.evaluate("() => document.getElementById('agd-img').currentSrc")
                    images_seen.add(re.sub(r"^https?://[^/]+", "", src).split("?")[0])
                    if not ok:
                        bad_img.append(i)
                    shot(pg, f"demo-{prod}-{i + 1:02d}-{w}.png")
                chk(f"{w} demo {prod}: frames load", not bad_img, str(bad_img))
                if w == 1440:
                    pg.click("#agd-next")
                    first = pg.evaluate("() => document.getElementById('agd-img').getAttribute('src')")
                    pg.click("#agd-prev")
                    second = pg.evaluate("() => document.getElementById('agd-img').getAttribute('src')")
                    chk(f"{w} demo {prod}: next/prev change the frame", first != second, f"{first} / {second}")
                    inside = pg.evaluate("() => document.activeElement && !!document.activeElement.closest('.agd')")
                    chk(f"{w} demo {prod}: focus stays inside", inside)
                pg.keyboard.press("Escape")
                pg.wait_for_selector(".agd", state="hidden", timeout=2000)
                chk(f"{w} demo {prod}: Esc closes", not pg.locator(".agd").is_visible())
                back = pg.evaluate("() => document.activeElement && document.activeElement.getAttribute('data-demo')")
                chk(f"{w} demo {prod}: focus returns to the button", back == prod, str(back))
                btn.click()
                pg.wait_for_selector(".agd:not([hidden])", timeout=3000)
                pg.click("#agd-close")
                pg.wait_for_selector(".agd", state="hidden", timeout=2000)
                chk(f"{w} demo {prod}: the button closes", not pg.locator(".agd").is_visible())
                overflow = pg.evaluate("() => document.body.style.overflow")
                chk(f"{w} demo {prod}: page scroll is back", overflow == "", repr(overflow))
            chk(f"{w} demos: console clean", not errors, "; ".join(errors[:3]))
            ctx.close()

        # reduced motion: no autoplay
        ctx = br.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce", service_workers="block")
        pg = ctx.new_page(); block_metrika(pg); mock_api(pg)
        pg.goto(base + "/", wait_until="load")
        pg.click('#tarify button[data-demo="start"]')
        pg.wait_for_selector(".agd:not([hidden])")
        pg.wait_for_timeout(3800)
        cur = pg.evaluate("() => document.querySelector('.agd-step.on') && Array.from(document.querySelectorAll('.agd-step')).indexOf(document.querySelector('.agd-step.on'))")
        chk("reduced motion: the demo does not autoplay", cur == 0, str(cur))
        ctx.close()

        # ---- 3. the consents block the payment
        def fill_dialog(pg):
            pg.fill("#pay-email", EMAIL)
            pg.fill("#pay-contact", CONTACT)

        ctx, pg, errors = new_page(1440, 900, "/")
        pg.click('#hero a[data-pay][data-service-id="setup-start"]')
        pg.wait_for_selector("#pay-dialog[open]")
        chk("start: the payment dialog opens at 25 000 ₽", "25 000 ₽" in pg.inner_text("#pay-price"), pg.inner_text("#pay-price"))
        boxes = ["#pay-consent", "#pay-consent-pd", "#pay-consent-rd"]
        chk("start: three consent ticks are visible", all(pg.locator(b).is_visible() for b in boxes), str([pg.locator(b).is_visible() for b in boxes]))
        chk("start: the ticks are not pre-set", not any(pg.locator(b).is_checked() for b in boxes))
        chk("start: the remote access text links to /soglasie-dostup.html", pg.locator('#pay-consent-rd-text-setup-start a[href$="/soglasie-dostup.html"]').count() == 1)
        shot(pg, "dialog-start-1440.png")
        fill_dialog(pg)
        pg.click("#pay-submit"); pg.wait_for_timeout(200)
        chk("start: no ticks -> no request", len(state["posts"]) == 0 and "согласие" in pg.inner_text("#pay-status").lower(), pg.inner_text("#pay-status"))
        for missing in boxes:
            for b in boxes:
                (pg.check if b != missing else pg.uncheck)(b)
            pg.click("#pay-submit"); pg.wait_for_timeout(150)
            chk(f"start: without {missing} -> no request", len(state["posts"]) == 0, pg.inner_text("#pay-status"))
        for b in boxes:
            pg.check(b)
        pg.click("#pay-submit")
        try:
            pg.wait_for_url(re.compile(r"securepay\.tinkoff\.ru"), timeout=4000)
        except Exception:
            pass
        chk("start: all ticks -> one request and the way to the bank", len(state["posts"]) == 1 and state["bank_hits"] >= 1, f"posts={len(state['posts'])} bank={state['bank_hits']}")
        if state["posts"]:
            b = state["posts"][0]
            chk("start: the order carries the product, the consent version and no test token", b.get("product") == "setup-start" and b.get("consent_version") == "setup-v4-2026-12" and "tp" not in b , json.dumps({k: b[k] for k in ("product", "consent_version") if k in b}))
        ctx.close()

        # ---- 4. deep link /?product=
        for q, expect, why in (("setup-start", "pay", "start opens the payment dialog"),
                               ("setup-max-agent", "order", "the closed MAX agent shows its request dialog"),
                               ("setup-vip", "order", "VIP stays a request"),
                               ("setup-vip&tp=SOMETOKEN12345", "order", "a token does not open VIP (never-pay ban)"),
                               ("nonexistent", "none", "an unknown product opens nothing")):
            ctx, pg, errors = new_page(1440, 900, f"/?product={q}")
            pg.wait_for_timeout(300)
            pay = pg.locator("#pay-dialog[open]").count(); order = pg.locator("#order-dialog[open]").count()
            got = "pay" if pay else ("order" if order else "none")
            chk(f"deep link {q.split('&')[0]}: {why}", got == expect, got)
            if q == "setup-max-agent":
                shot(pg, "dialog-max-signup-1440.png")
            ctx.close()

        # ---- 5. test link, kind «price»
        ctx, pg, errors = new_page(1440, 900, "/?product=setup-start&tp=PRICETOKEN12345")
        chk("tp price: the dialog of the product opens", pg.locator("#pay-dialog[open]").count() == 1)
        chk("tp: the token is removed from the address bar", "tp=" not in pg.url, pg.url)
        chk("tp price: the sum is not taken from the markup before the answer", "100" not in pg.inner_text("#pay-price") and "25 000" not in pg.inner_text("#pay-price"), pg.inner_text("#pay-price"))
        fill_dialog(pg)
        for b in ["#pay-consent", "#pay-consent-pd", "#pay-consent-rd"]:
            pg.check(b)
        state["amount"] = 10000
        pg.click("#pay-submit")
        try:
            pg.wait_for_url(re.compile(r"securepay\.tinkoff\.ru"), timeout=4000)
        except Exception:
            pass
        chk("tp price: one request with the token", len(state["posts"]) == 1 and state["posts"][0].get("tp") == "PRICETOKEN12345", json.dumps(state["posts"])[:200])
        chk("tp price: way to the bank", state["bank_hits"] >= 1, str(state["bank_hits"]))
        ctx.close()
        for kop, shown_expected in ((10000, "100 ₽"), (12300, "123 ₽")):
            ctx = br.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            pg = ctx.new_page()
            seen_prices: list[str] = []
            # every text the dialog shows as the sum, recorded before the page leaves for the bank
            pg.expose_function("__priceSeen", lambda t: seen_prices.append(t))
            pg.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
                const el = document.getElementById('pay-price'); if (!el) return;
                new MutationObserver(() => window.__priceSeen(el.textContent)).observe(el, {childList: true, characterData: true, subtree: true});
            });""")
            block_metrika(pg); mock_api(pg)
            state.update(posts=[], mode="ordinary", bank_hits=0, amount=kop)
            pg.goto(base + "/?product=setup-start&tp=PRICETOKEN12345", wait_until="load")
            fill_dialog(pg)
            for b in ["#pay-consent", "#pay-consent-pd", "#pay-consent-rd"]:
                pg.check(b)
            pg.click("#pay-submit")
            try:
                pg.wait_for_url(re.compile(r"securepay\.tinkoff\.ru"), timeout=4000)
            except Exception:
                pass
            chk(f"tp price: the dialog shows the sum of the answer ({kop} kopecks -> {shown_expected}), not the markup", shown_expected in seen_prices, str(seen_prices))
            chk(f"tp price {shown_expected}: then the way to the bank", state["bank_hits"] >= 1)
            ctx.close()
        state["amount"] = 10000

        # ---- 6. test link, kind «comp» on a closed product
        ctx, pg, errors = new_page(1440, 900, "/?product=setup-max-agent&tp=COMPTOKEN123456", mode="comp")
        chk("tp comp: the dialog of the closed product opens", pg.locator("#pay-dialog[open]").count() == 1 and pg.locator("#order-dialog[open]").count() == 0)
        fill_dialog(pg)
        for b in ["#pay-consent", "#pay-consent-pd", "#pay-consent-rd"]:
            pg.check(b)
        pg.click("#pay-submit")
        pg.wait_for_selector("#pay-done:not([hidden])", timeout=4000)
        chk("tp comp: the screen «Заказ оформлен»", "Заказ оформлен" in pg.inner_text("#pay-done"), pg.inner_text("#pay-done")[:80])
        chk("tp comp: the link to the bot is the one of the answer", pg.get_attribute("#done-link", "href") == BOT and pg.locator("#done-link").is_visible(), str(pg.get_attribute("#done-link", "href")))
        chk("tp comp: the code and the number are shown", CODE in pg.inner_text("#pay-done") and "AV-3F2A9C1B" in pg.inner_text("#pay-done"))
        chk("tp comp: the form is hidden, no way to the bank", pg.locator("#pay-form").is_hidden() and state["bank_hits"] == 0)
        chk("tp comp: one request, for the MAX product", len(state["posts"]) == 1 and state["posts"][0].get("product") == "setup-max-agent", json.dumps(state["posts"])[:160])
        shot(pg, "dialog-comp-done-1440.png")
        ctx.close()

        # ---- 7. test link refused
        ctx, pg, errors = new_page(1440, 900, "/?product=setup-start&tp=BADTOKEN1234567", mode="bad")
        fill_dialog(pg)
        for b in ["#pay-consent", "#pay-consent-pd", "#pay-consent-rd"]:
            pg.check(b)
        pg.click("#pay-submit")
        pg.wait_for_function("() => document.getElementById('pay-status').dataset.state === 'error'", timeout=4000)
        pg.wait_for_timeout(500)
        txt = pg.inner_text("#pay-status")
        chk("tp bad: an explicit error", "недействительна" in txt, txt)
        chk("tp bad: no second request, no catalog price, no bank", len(state["posts"]) == 1 and state["bank_hits"] == 0 and "tp" in state["posts"][0], f"posts={len(state['posts'])} bank={state['bank_hits']}")
        chk("tp bad: no «Заказ оформлен»", pg.locator("#pay-done").is_hidden())
        shot(pg, "dialog-tp-bad-1440.png")
        ctx.close()

        # ---- 8. a test link of one product does not open another one
        ctx, pg, errors = new_page(1440, 900, "/?product=setup-start&tp=PRICETOKEN12345")
        pg.keyboard.press("Escape")
        pg.click('#hero a[data-pay][data-service-id="setup-max-agent"]')
        pg.wait_for_timeout(250)
        chk("tp of Start does not open the MAX dialog", pg.locator("#order-dialog[open]").count() == 1 and pg.locator("#pay-dialog[open]").count() == 0)
        ctx.close()

        # ---- 9. the signup button and the closed payment without a token
        ctx, pg, errors = new_page(1440, 900, "/")
        pg.click('#tarify a[data-pay][data-service-id="setup-max-agent"]')
        pg.wait_for_timeout(250)
        chk("«Записаться» opens the request dialog, not the payment", pg.locator("#order-dialog[open]").count() == 1 and pg.locator("#pay-dialog[open]").count() == 0 and len(state["posts"]) == 0)
        ctx.close()

        br.close()

    # ---- 10. the inventory of images
    unknown = [p for p in sorted(images_seen) if not any(rx.search(p) for rx, _ in INV)]
    chk("inventory: every image has a mark", not unknown, str(unknown))
    inv_lines = []
    for p in sorted(images_seen):
        mark = next((m for rx, m in INV if rx.search(p)), "НЕТ ОТМЕТКИ")
        inv_lines.append(f"{p}\t{mark}")
    (out / "image-inventory.tsv").write_text("path\tmark (no people, no foreign data)\n" + "\n".join(inv_lines) + "\n", encoding="utf-8")

    failed = [c for c in checks if not c[1]]
    for n, ok, det in checks:
        if not ok:
            print(f"FAIL {n} {det}")
    print(f"images inventoried: {len(images_seen)} (out/uat/image-inventory.tsv)")
    print(f"G-F3 status={'ok' if not failed else 'fail'} checks={len(checks)} passed={len(checks) - len(failed)} failed={len(failed)} screens={screens[0]} out={out}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
