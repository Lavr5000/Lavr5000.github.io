#!/usr/bin/env python
"""id-komplekt.html while new orders are closed (since 2026-12-23). Playwright, the API is a stand-in, nothing leaves the PC.

    python tests/idk_closed_check.py [--shots DIR] [--width 1440|390]

Without --width both sizes run one after another; two runs with --width can go at the same time.

  а) a visitor: the notice, the bot link of the card in products.html, the link to the contacts, noindex; no form, no price, no order code loaded, no API request;
  б) a browser that keeps the token of an earlier order: its status, the payment and the download still work,
     a new order is not offered;
  в) an order older than 30 days, a broken record: the page of a visitor; an unknown token: the refusal text;
  г) the order code did not load: the text with the link to the contacts, the saved order is kept;
  д) no page errors, no CSP violations, no horizontal scroll at 1440 and 390 px.
Last line: IDK-CLOSED status=ok|fail checks=<n>/<n>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v2_gate import Served  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

PAGE = "/id-komplekt.html"
ROOT = Path(__file__).resolve().parent.parent
NOTICE = "Заказ на этой странице закрыт. Комплект исполнительной документации можно заказать в боте."
LOAD_FAILED = "Не удалось показать ваш заказ. Обновите страницу или напишите нам."
TOKEN = "order_CHECK"
DAY = 86400 * 1000
PAY_URL = "https://securepay.tinkoff.ru/new/check"
FILE_URL = "https://api.ai-vibes.ru/k/" + "a" * 32
QUOTE = {"tier": "ks2", "acts_count": 34, "amount": 1000, "composition": [{"title": "Акты скрытых работ", "count": 34}],
         "missing": ["Паспорта на трубы"]}
SIZES = ((1440, 900), (390, 844))
RESULTS: list[bool] = []


def check(ok, name: str, seen="") -> None:
    RESULTS.append(bool(ok))
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" | seen: {str(seen)[:200]}"), flush=True)


class Visit:
    """One page view in a clean browser context; `saved` is the record of the earlier order in localStorage."""

    def __init__(self, br, base, size, saved=None, answer=None, status=200, broken="", clock=False):
        self.calls: list[tuple[str, str, str]] = []
        self.files: list[str] = []
        self.errors: list[str] = []
        self.bank: list[str] = []
        self.ctx = br.new_context(viewport={"width": size[0], "height": size[1]}, is_mobile=size[0] < 500, locale="ru-RU")
        host = urlparse(base).netloc
        self.ctx.route(re.compile(rf"^https?://(?!{re.escape(host)}(/|$))"), lambda r: r.abort())
        self.ctx.route(re.compile(r"^https://securepay\.tinkoff\.ru/"), lambda r: (
            self.bank.append(r.request.url), r.fulfill(status=200, content_type="text/html", body="bank"))[1])

        def api(route, request):
            cors = {"access-control-allow-origin": request.headers.get("origin", "*"),
                    "access-control-allow-headers": "content-type, authorization, idempotency-key",
                    "access-control-allow-methods": "POST, GET, OPTIONS"}
            if request.method == "OPTIONS":
                return route.fulfill(status=204, headers=cors)
            self.calls.append((request.method, urlparse(request.url).path, request.headers.get("authorization", "")))
            if status == 0:
                return route.abort()      # no answer at all
            return route.fulfill(status=status, headers=cors, content_type="application/json", body=json.dumps(answer or {}))

        self.ctx.route(re.compile(r"^https://api\.ai-vibes\.ru/"), api)
        if broken:      # this file of the site does not load
            self.ctx.route(re.compile(rf"/{re.escape(broken)}(\?|$)"), lambda r: r.abort())
        self.page = self.ctx.new_page()
        if clock:
            self.page.clock.install()
        self.page.on("request", lambda r: self.files.append(urlparse(r.url).path))
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("console", lambda c: self.errors.append(c.text)
                     if c.type == "error" and "Content Security" in c.text else None)
        if saved is not None:
            raw = saved if isinstance(saved, str) else None
            age = 0 if raw else saved
            self.ctx.add_init_script(
                "if (location.host === %s && !sessionStorage.seeded) { sessionStorage.seeded = 1;"
                " localStorage.setItem('av-idk:order', %s); }" % (
                    json.dumps(host), json.dumps(raw) if raw else
                    "JSON.stringify({token: %s, number: 'IDK-CHECK', at: Date.now() - %d})" % (json.dumps(TOKEN), age)))
        self.page.goto(base + PAGE)
        self.page.wait_for_load_state("load")
        self.page.wait_for_timeout(500)

    def text(self) -> str:
        return re.sub(r"\s+", " ", self.page.locator("main").inner_text())

    def fits(self) -> bool:
        return self.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def as_visitor(v: Visit, label: str) -> None:
    text = v.text()
    check(NOTICE in text, f"{label}: the notice is shown", text)
    check(v.page.locator("main form, main input, main button").count() == 0, f"{label}: no form, no fields")
    check("₽" not in text and "руб" not in text.lower(), f"{label}: no price", text)
    check(v.page.locator("#idk-body").is_hidden(), f"{label}: the block of an earlier order is hidden")
    check(not v.calls, f"{label}: no API request", v.calls)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="")
    ap.add_argument("--width", type=int, choices=[s[0] for s in SIZES])
    args = ap.parse_args()
    shots = args.shots
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)

    with Served(None) as served, sync_playwright() as pw:
        br = pw.chromium.launch()
        for size in (s for s in SIZES if args.width in (None, s[0])):
            w = size[0]

            def shot(v, name):
                if shots:
                    v.page.screenshot(path=str(Path(shots) / f"{name}-{w}.png"), full_page=True)

            def done(v, label):
                check(v.fits(), f"{w} {label}: no horizontal scroll")
                check(not v.errors, f"{w} {label}: no page errors, no CSP violations", v.errors)
                v.ctx.close()

            # --- а) a visitor ---
            v = Visit(br, served.base, size)
            as_visitor(v, f"{w} visitor")
            check(v.page.locator('meta[name="robots"]').get_attribute("content") == "noindex", f"{w} visitor: noindex")
            loaded = [f for f in v.files if re.search(r"idk-(order|page)\.js|idk\.config\.js", f)]
            check(not loaded, f"{w} visitor: the order code is not loaded", loaded)
            check("/idk-status.js" in v.files, f"{w} visitor: idk-status.js is loaded")
            hrefs = v.page.eval_on_selector_all("main a", "a => a.map(x => x.getAttribute('href'))")
            card = re.search(r'data-uslugi-id="stroi-id".*?href="([^"]+)"[^>]*>Заказать в боте<',
                             (ROOT / "products.html").read_text(encoding="utf-8"), re.S)
            check(card and hrefs == [card.group(1), "/#contact"],
                  f"{w} visitor: two links - the bot link of the card in products.html, the contacts", hrefs)
            check(v.page.locator("main a.btn-pay").inner_text().strip() == "Заказать в боте", f"{w} visitor: the main button")
            meta = v.page.locator('meta[name="description"]').get_attribute("content")
            check(meta == NOTICE, f"{w} visitor: the description says the same", meta)
            shot(v, "closed")
            v.page.click('main a[href="/#contact"]')
            v.page.wait_for_url(re.compile(r"/#contact$"), timeout=5000)
            check(v.page.locator("#contact").count() == 1, f"{w} visitor: the contacts section is on the main page")
            check(not v.errors, f"{w} visitor: no page errors, no CSP violations", v.errors)
            v.ctx.close()

            # --- б) an earlier order ---
            v = Visit(br, served.base, size, saved=DAY, answer={"stage": "queued"})
            v.page.wait_for_selector(".idk-ladder", timeout=5000)
            check("IDK-CHECK" in v.text() and "бесплатный разбор" in v.text(), f"{w} queued: the number and the status", v.text())
            check(NOTICE in v.text(), f"{w} queued: the notice stays")
            check(v.page.locator("main form, main input").count() == 0, f"{w} queued: no form on the page")
            check(all(c == ("GET", "/api/status", f"Bearer {TOKEN}") for c in v.calls) and v.calls,
                  f"{w} queued: only the status is asked, with the saved token", v.calls)
            done(v, "queued")

            v = Visit(br, served.base, size, saved=DAY, answer={"stage": "awaiting_payment", "payment_url": PAY_URL, "quote": QUOTE})
            v.page.wait_for_selector(".idk-pay", timeout=5000)
            check("Акты скрытых работ" in v.text() and "Паспорта на трубы" in v.text(), f"{w} payment: the composition", v.text())
            check(v.fits(), f"{w} payment: no horizontal scroll")
            shot(v, "earlier-order-payment")
            v.page.click(".idk-pay")
            v.page.wait_for_url(re.compile(r"securepay\.tinkoff\.ru"), timeout=5000)
            check(v.bank == [PAY_URL], f"{w} payment: the button opens the bank", v.bank)
            v.page.goto(served.base + PAGE)      # the return from the bank
            v.page.wait_for_selector(".idk-pay", timeout=5000)
            check(True, f"{w} payment: the return from the bank shows the order again")
            check(not v.errors, f"{w} payment: no page errors, no CSP violations", v.errors)
            v.ctx.close()

            v = Visit(br, served.base, size, saved=DAY, answer={"stage": "delivered", "download_url": FILE_URL, "quote": QUOTE})
            v.page.wait_for_selector(".idk-download", timeout=5000)
            check(v.page.locator(".idk-download").get_attribute("href") == FILE_URL, f"{w} delivered: the download link")
            check(v.page.locator(".idk-again").count() == 1 and v.page.locator(".idk-again").is_hidden(),
                  f"{w} delivered: a new order is not offered")
            done(v, "delivered")

            v = Visit(br, served.base, size, saved=DAY, answer={"stage": "failed", "message": "Комплект собрать не удалось."})
            v.page.wait_for_selector(".idk-again", state="attached", timeout=5000)
            check("Комплект собрать не удалось." in v.text(), f"{w} failed: the server message", v.text())
            check(v.page.locator(".idk-again").is_hidden(), f"{w} failed: a new order is not offered")
            done(v, "failed")

            # --- в) nothing to show ---
            for label, saved in (("older than 30 days", 31 * DAY), ("broken record", "{not json")):
                v = Visit(br, served.base, size, saved=saved, answer={"stage": "queued"})
                as_visitor(v, f"{w} {label}")
                done(v, label)
            v = Visit(br, served.base, size, saved=DAY, status=403, answer={"error": "bad_order_token"})
            check("Заказ не найден или срок доступа к нему истёк." in v.text(), f"{w} unknown token: the refusal text", v.text())
            check(v.page.locator(".idk-again").is_hidden(), f"{w} unknown token: a new order is not offered")
            done(v, "unknown token")

            v = Visit(br, served.base, size, saved=DAY, answer={"stage": "awaiting_upload"})
            seen = re.sub(r"\s+", " ", v.page.locator('[data-idk="message"]').inner_text()).strip()
            check(seen == "Этот заказ не был отправлен на разбор. Если он вам нужен, напишите нам.",
                  f"{w} files never sent: no word about choosing the files again", seen)
            check(v.page.locator('[data-idk="message"] a').get_attribute("href") == "/#contact", f"{w} files never sent: the contacts")
            done(v, "files never sent")
            for label, status in (("no network", 0), ("server error", 500)):
                v = Visit(br, served.base, size, saved=DAY, status=status, answer={}, clock=True)
                texts = []
                for _ in range(12):       # the page asks 8 times, 5-15 s apart: its clock is moved on
                    texts.append(re.sub(r"\s+", " ", v.page.locator('[data-idk="message"]').inner_text()).strip())
                    v.page.clock.run_for(20000)
                    v.page.wait_for_timeout(60)
                check(texts[0] == "Не удалось получить статус заказа. Пробуем ещё раз…", f"{w} {label}: the text while it tries", texts[0])
                check(texts[-1] == "Не удалось получить статус заказа. Обновите страницу или напишите нам.",
                      f"{w} {label}: the text after the last try", texts[-1])
                check(len(v.calls) == 8, f"{w} {label}: 8 tries, then silence", len(v.calls))
                check("av-idk" in v.page.evaluate("Object.keys(localStorage).join()"), f"{w} {label}: the saved order is kept")
                done(v, label)

            # --- г) the order code did not load (the file itself, a module it needs) ---
            for broken in ("idk-order.js", "assets/order-api.js"):
                v = Visit(br, served.base, size, saved=DAY, answer={"stage": "queued"}, broken=broken)
                v.page.wait_for_selector("#idk-body", state="visible", timeout=5000)
                seen = re.sub(r"\s+", " ", v.page.locator('[data-idk="message"]').inner_text()).strip()
                check(seen == LOAD_FAILED, f"{w} no {broken}: the text", seen)
                check(v.page.locator('[data-idk="message"] a').get_attribute("href") == "/#contact",
                      f"{w} no {broken}: the link to the contacts")
                shot(v, "order-not-loaded")
                check(v.fits(), f"{w} no {broken}: no horizontal scroll")
                check("av-idk" in v.page.evaluate("Object.keys(localStorage).join()"), f"{w} no {broken}: the saved order is kept")
                check(not v.errors, f"{w} no {broken}: no page errors, no CSP violations", v.errors)
                v.ctx.close()
                v = Visit(br, served.base, size, broken=broken)
                as_visitor(v, f"{w} no {broken}, visitor")
                done(v, f"no {broken}, visitor")
        br.close()

    ok = sum(RESULTS)
    good = ok == len(RESULTS) and ok > 0
    print(f"IDK-CLOSED status={'ok' if good else 'fail'} checks={ok}/{len(RESULTS)}")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
