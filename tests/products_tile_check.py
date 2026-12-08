#!/usr/bin/env python
"""Builders tab products.html: exactly two services ordered in the MAX bot (PO 06.12 §2.8, 07.12 Р-1-А).

    python tests/products_tile_check.py [--shots DIR] [--kit-catalog PATH]

Serves the working tree on 127.0.0.1 (helpers of tests/v2_gate.py); every request to https://api.ai-vibes.ru/** is
intercepted (no real API call). Checks:

  * the catalog holds exactly 2 tiles article.card[data-uslugi-id] with ids stroi-id, stroi-rd; no other card on the
    tab (no 990 ₽ tile, no request cards, no «Готовятся», no #apps section); no [data-vd-open] / [data-request];
  * each tile: title, «1 000 ₽», «Что прислать», «Что получите», «обычно в течение рабочего дня» (never «5 минут»
    or «3 часа»), button «Заказать в боте» -> https://max.ru/id644404692540_3_bot?start=usl-<id>;
  * the lead carries «С промокодом … 750 ₽» and the line «Работу выполняет ИИ-агент; результат — черновик для
    проверки ПТО»;
  * the gated tiles of products.js (pdf-tables, id-komplekt) stay off the tab even when the backend answers
    "public" for their gates;
  * the ids match the services of the kit catalog (catalog/uslugi.json of client-agent-kit*): audience stroiteli,
    price 100000 / promo 75000 kop. `enabled` is reported (INFO) — it is the owner's switch, not this page's;
  * old addresses: /vedomost.html -> the tab (#catalog); /vedomost.html?x=1 -> /products.html?x=1#vedomost with the
    order dialog open; /products.html#pdf-tables still opens the pdf-tables dialog; old anchors #documents,
    #service-3, #service-4 exist;
  * no console error / page exception.
Last line: PTILE status=ok|fail checks=<n>/<n>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v2_gate import Served, settle, block_metrika  # noqa: E402

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.ai-vibes.ru"
PAGE = "/products.html"
BOT = "https://max.ru/id644404692540_3_bot?start=usl-"
IDS = ["stroi-id", "stroi-rd"]
TITLES = {"stroi-id": "Комплект исполнительной документации", "stroi-rd": "Извлечение данных из РД"}
AGENT_LINE = "Работу выполняет ИИ-агент; результат — черновик для проверки ПТО."
KIT_DIRS = ["client-agent-kit-stroi-ruchnoy", "client-agent-kit-stroi", "client-agent-kit"]

RESULTS: list[tuple[bool, str]] = []
INFO: list[str] = []


def check(ok: bool, name: str) -> bool:
    RESULTS.append((bool(ok), name))
    return bool(ok)


def kit_catalog(explicit: str | None) -> Path | None:
    if explicit:
        return Path(explicit)
    projects = ROOT.parents[1]          # .../0 ProEKTi
    for d in KIT_DIRS:
        p = projects / d / "catalog" / "uslugi.json"
        if p.is_file():
            try:
                if any(s.get("id") in IDS for s in json.loads(p.read_text(encoding="utf-8")).get("services", [])):
                    return p
            except Exception:  # noqa: BLE001
                continue
    return None


def check_catalog(path: Path | None) -> None:
    if not check(path is not None, "kit catalog with stroi-* services found"):
        return
    svcs = {s["id"]: s for s in json.loads(path.read_text(encoding="utf-8"))["services"]}
    for sid in IDS:
        s = svcs.get(sid)
        if not check(s is not None, f"catalog: {sid} exists ({path})"):
            continue
        check(s.get("audience") == "stroiteli", f"catalog: {sid} audience stroiteli")
        check(s.get("price_kop") == 100000, f"catalog: {sid} price 1 000 ₽ ({s.get('price_kop')})")
        check(s.get("promo_price_kop") == 75000, f"catalog: {sid} promo 750 ₽ ({s.get('promo_price_kop')})")
        INFO.append(f"catalog {sid} enabled={s.get('enabled')} (owner's switch)")


def collect_errors(page, errors: list[str]) -> None:
    page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))

    def on_console(m):
        if m.type != "error":
            return
        url = (m.location or {}).get("url", "") or ""
        if "api.ai-vibes.ru" in m.text or "yandex" in m.text or "yandex" in url:
            return
        errors.append(m.text)
    page.on("console", on_console)


def new_ctx(browser, width=1440, height=900):
    ctx = browser.new_context(viewport={"width": width, "height": height})
    block_metrika(ctx)
    # gates answer "public": the gated tiles must still stay off the tab
    ctx.route(f"{API}/**", lambda route, req: route.fulfill(
        status=200, content_type="application/json", body='{"pdf_tables":"public","idk":"public"}'))
    return ctx


def tab(browser, served, shots):
    ctx = new_ctx(browser)
    page = ctx.new_page()
    errors: list[str] = []
    collect_errors(page, errors)
    page.goto(served.base + PAGE)
    settle(page, 900)
    cat = page.locator("#catalog-section")
    tiles = cat.locator("article.card")
    check(tiles.count() == 2, f"tab: exactly 2 tiles ({tiles.count()})")
    check(page.locator("main article.card").count() == 2, f"tab: no other cards ({page.locator('main article.card').count()})")
    got = [tiles.nth(i).get_attribute("data-uslugi-id") for i in range(tiles.count())]
    check(got == IDS, f"tab: ids {got}")
    check(page.locator("[data-vd-open]").count() == 0, "tab: no [data-vd-open]")
    check(page.locator("[data-request]").count() == 0, "tab: no [data-request]")
    check(page.locator("[data-product]").count() == 0, f"tab: no gated product tile ({page.locator('[data-product]').count()})")
    check(page.locator("#apps").count() == 0, "tab: no #apps section")
    main_text = page.locator("main").inner_text()
    check("Готовятся" not in main_text, "tab: no «Готовятся»")
    check("990" not in main_text, "tab: no 990 ₽ on the visible page")
    for bad in ("5 минут", "3 часа", "5 мин"):
        check(bad not in main_text, f"tab: no promise «{bad}»")
    lead = cat.locator(".head").inner_text()
    check("750 ₽" in lead and "промокод" in lead.lower(), "tab: promo 750 ₽ in the lead")
    check(page.locator("[data-stroi-agent-line]").inner_text().strip() == AGENT_LINE, "tab: agent line verbatim")
    for i, sid in enumerate(IDS):
        t = tiles.nth(i)
        check(t.locator("h3").inner_text().strip() == TITLES[sid], f"{sid}: title")
        check(t.locator(".card-price").inner_text().strip() == "1 000 ₽", f"{sid}: price 1 000 ₽")
        text = t.inner_text()
        check("Что прислать" in text, f"{sid}: «Что прислать»")
        check("Что получите" in text, f"{sid}: «Что получите»")
        check("обычно в течение рабочего дня" in text, f"{sid}: «обычно в течение рабочего дня»")
        # PO 08.12 08:01 «Убрать ссылки, доделать»: no order link until the order server knows stroi-* (put back after the fix)
        check(t.locator("a.btn-pay").count() == 0, f"{sid}: no order link while orders are closed")
        check(t.locator("[data-stroi-soon]").inner_text().strip() == "Приём заказов откроется скоро", f"{sid}: soon line")
    check("где есть скрытые работы" in tiles.nth(0).inner_text(), "stroi-id: «РД любого раздела, где есть скрытые работы» (R1-23)")
    for anchor in ("documents", "service-3", "service-4", "catalog"):
        check(page.locator(f"#{anchor}").count() == 1, f"tab: old anchor #{anchor}")
    if shots:
        page.screenshot(path=str(shots / "products-1440.png"), full_page=True)
    check(not errors, f"tab: console/page errors {errors[:2]}")
    ctx.close()
    if shots:
        ctx = new_ctx(browser, 390, 844)
        page = ctx.new_page()
        page.goto(served.base + PAGE + "#catalog")
        settle(page, 900)
        page.screenshot(path=str(shots / "products-390.png"), full_page=True)
        ctx.close()


def old_addresses(browser, served):
    ctx = new_ctx(browser)
    page = ctx.new_page()
    errors: list[str] = []
    collect_errors(page, errors)
    page.goto(served.base + "/vedomost.html")
    page.wait_for_url("**/products.html#catalog", timeout=8000)
    check(page.url.endswith("/products.html#catalog"), f"vedomost bare -> tab ({page.url})")
    settle(page, 500)
    check(not page.evaluate("document.getElementById('vd-dialog').open"), "vedomost bare: dialog stays closed")
    page.goto(served.base + "/vedomost.html?order=x1")
    page.wait_for_url("**/products.html?order=x1#vedomost", timeout=8000)
    settle(page, 900)
    check("/products.html?order=x1" in page.url, f"vedomost with params -> as before ({page.url})")
    check(page.evaluate("document.getElementById('vd-dialog').open"), "vedomost with params: order dialog open")
    check(not errors, f"vedomost forward: console/page errors {errors[:2]}")
    errors.clear()
    page.goto(served.base + "/pdf-tables.html")
    page.wait_for_url("**/products.html#pdf-tables", timeout=8000)
    settle(page, 900)
    check(page.evaluate("document.getElementById('pt-dialog').open"), "pdf-tables.html: dialog still opens")
    # pdf-tables.html (untouched, pre-existing) carries an inline <style> its own CSP blocks: known, not this change
    known = [e for e in errors if "Applying inline style violates" in e]
    if known:
        INFO.append("pdf-tables.html: inline <style> blocked by its CSP (pre-existing, untouched)")
    rest = [e for e in errors if e not in known]
    check(not rest, f"pdf-tables forward: console/page errors {rest[:2]}")
    ctx.close()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default=None)
    ap.add_argument("--kit-catalog", default=None)
    args = ap.parse_args()
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    check_catalog(kit_catalog(args.kit_catalog))
    with Served(None) as served:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            tab(browser, served, shots)
            old_addresses(browser, served)
            browser.close()

    for line in INFO:
        print(f"INFO {line}")
    ok = sum(1 for r, _ in RESULTS if r)
    for r, name in RESULTS:
        if not r:
            print(f"FAIL {name}")
    print(f"PTILE status={'ok' if ok == len(RESULTS) else 'fail'} checks={ok}/{len(RESULTS)}")
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
