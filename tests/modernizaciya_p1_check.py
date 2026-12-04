#!/usr/bin/env python
"""Eval-First acceptance gate for Package 1 (М5, М3, М4, М1).

    python -X utf8 tests/modernizaciya_p1_check.py

Serves the working tree on 127.0.0.1 and checks every Package 1 requirement on
390x844 and 1440x900 with network isolation (zero foreign requests allowed).
Exit 0 = all checks passed; 1 = one or more checks failed.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from v2_gate import Served, block_metrika, preview_api_stub, settle  # noqa: E402


def check_static() -> list[str]:
    bad: list[str] = []
    idx = (ROOT / "index.html").read_text(encoding="utf-8")
    svc = (ROOT / "services.js").read_text(encoding="utf-8")
    llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
    kv = (ROOT / "assets" / "scene2" / "kvartira.js").read_text(encoding="utf-8")
    rl = (ROOT / "rieltor" / "index.html").read_text(encoding="utf-8")

    # М3: 25 000 ₽ on home, services.js, llms.txt; no 7 500 ₽ or US model lock-in
    for needle in ("7 500", "7500", "750000", "младший тариф"):
        if needle.lower() in idx.lower():
            bad.append(f"M3: index.html still contains {needle!r}")
    for needle in ("25 000 ₽", 'data-amount="2500000"', '"price":"25000"'):
        if needle not in idx:
            bad.append(f"M3: index.html missing {needle!r}")
    if idx.count("25 000 ₽") < 6:
        bad.append(f"M3: index.html expected >= 6 occurrences of '25 000 ₽', got {idx.count('25 000 ₽')}")
    if 'id: "setup-start"' not in svc or '"25000"' not in svc or '"25 000 ₽"' not in svc:
        bad.append("M3: services.js setup-start does not have price 25000 / 25 000 ₽")
    if "7 500 ₽" in llms or "25 000 ₽" not in llms:
        bad.append("M3: llms.txt not updated from 7 500 ₽ to 25 000 ₽")

    # М4: max-agent tile present in #tarify
    for needle in ('id="max-agent"', "Универсальный агент в мессенджере MAX", "скоро", "GLM", "DeepSeek", "белых списках"):
        if needle not in idx:
            bad.append(f"M4: index.html missing {needle!r}")

    # М5: no stage captions in kvartira.js
    for stage in ("Пустая квартира", "Расстановка мебели", "Свет и уют", "Готово к показу", "Ключи на столе"):
        if stage in kv:
            bad.append(f"M5: assets/scene2/kvartira.js still has stage label {stage!r}")

    # М1: updated #vazhno on /rieltor/
    m = re.search(r'<section\b[^>]*id="vazhno"[^>]*>(.*?)</section>', rl, re.S)
    if not m:
        bad.append("M1: section#vazhno missing in rieltor/index.html")
    else:
        vazhno = m.group(1)
        if "Справка — не оценка" in vazhno:
            bad.append("M1: rieltor/index.html #vazhno still has old heading 'Справка — не оценка'")
        for req in ("135-ФЗ", "Инвестподбор", "юрист", "визуализац", "Только текстом: голосовые сообщения бот не принимает."):
            if req.lower() not in vazhno.lower():
                bad.append(f"M1: rieltor/index.html #vazhno missing {req!r}")

    return bad


def check_browser() -> list[str]:
    from playwright.sync_api import sync_playwright

    bad: list[str] = []
    with Served(None, root=ROOT) as srv, sync_playwright() as p:
        br = p.chromium.launch()
        for vw, vh in ((390, 844), (1440, 900)):
            tag = f"{vw}x{vh}"
            c = br.new_context(
                locale="ru-RU",
                viewport={"width": vw, "height": vh},
                **({"is_mobile": True, "has_touch": True} if vw < 768 else {}),
            )
            c.route(re.compile(r"mc\.yandex|yandex\.ru/an|yastatic\.net"), lambda r: r.fulfill(status=200, content_type="application/javascript", body=""))
            preview_api_stub(c, srv.base)
            foreign: list[str] = []
            c.on("request", lambda r: foreign.append(r.url) if not r.url.startswith(srv.base) and not r.url.startswith("https://api.ai-vibes.ru") and "mc.yandex" not in r.url and "yandex.ru" not in r.url and "yastatic.net" not in r.url else None)

            pg = c.new_page()
            errors: list[str] = []
            pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            pg.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

            # 1) Home page: М3 + М4
            pg.goto(srv.base + "/", wait_until="load")
            settle(pg, 300)

            overflow = pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1")
            if overflow:
                bad.append(f"M3/M4 @{tag}: horizontal overflow on /")

            # М6: click setup-start opens the payment dialog with 25 000 ₽. Do not submit: that would call the live API.
            start_btn = pg.locator('#service-5 a[data-pay][data-service-id="setup-start"]')
            if start_btn.count() != 1:
                bad.append(f"M3 @{tag}: #service-5 setup-start button missing")
            else:
                start_btn.click()
                pg.wait_for_timeout(150)
                if not pg.locator("#pay-dialog[open]").count():
                    bad.append(f"M3 @{tag}: clicking setup-start did not open #pay-dialog")
                else:
                    price_txt = pg.locator("#pay-price").inner_text().strip()
                    if "25 000 ₽" not in price_txt:
                        bad.append(f"M3 @{tag}: #pay-price is {price_txt!r}, expected 25 000 ₽")
                    consent = pg.locator("#pay-consent-text-setup-start")
                    if not consent.count() or not consent.is_visible():
                        bad.append(f"M3 @{tag}: setup-start consent is not visible")
                    if pg.locator("#order-dialog[open]").count():
                        bad.append(f"M3 @{tag}: #order-dialog opened together with payment")
                    pg.locator("#pay-dialog .dlg-close").click()
                    pg.wait_for_timeout(100)

            # М4: #max-agent tile and interactive demo
            tile = pg.locator("#max-agent")
            if not tile.count() or not tile.is_visible():
                bad.append(f"M4 @{tag}: #max-agent tile missing or hidden")
            else:
                demo_btn = tile.locator("button[data-max-demo]")
                if not demo_btn.count():
                    bad.append(f"M4 @{tag}: demo button missing in #max-agent")
                else:
                    demo_btn.click()
                    pg.wait_for_timeout(150)
                    modal = pg.locator("#maxd-modal")
                    if not modal.count() or not modal.is_visible():
                        bad.append(f"M4 @{tag}: #maxd-modal did not open")
                    else:
                        fast = pg.locator("#maxd-fast")
                        if fast.count() and fast.is_visible():
                            fast.click()
                        # Wait for endcard (full scenario ~5.5 s at 1x, < 1.5 s at 6x)
                        try:
                            pg.locator("#maxd-feed .endcard").wait_for(state="visible", timeout=15000)
                        except Exception:
                            bad.append(f"M4 @{tag}: demo did not reach .endcard in 15 s")
                        feed_txt = pg.locator("#maxd-feed").inner_text()
                        for expected in ("Принял, работаю", "Готово", "Сводка"):
                            if expected not in feed_txt and "Готово" not in feed_txt:
                                bad.append(f"M4 @{tag}: demo feed missing {expected!r}")
                        if not pg.evaluate("() => window.__maxDemoStats && window.__maxDemoStats.chipPressed >= 1"):
                            bad.append(f"M4 @{tag}: demo did not press clarify button")
                        mod_ov = pg.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1")
                        if mod_ov:
                            bad.append(f"M4 @{tag}: horizontal overflow while demo modal open")
                        pg.locator("#maxd-close").click()
                        pg.wait_for_timeout(100)

            # 2) /rieltor/: М5 direct links & display
            for frag, target_sel in (
                ("#prodazha", 'h2#prodazha'),
                ("#arenda", 'h2#arenda'),
                ("#foto-plan", '[data-uslugi-id="foto-plan"]'),
                ("#invest-podbor", '[data-uslugi-id="invest-podbor"]'),
            ):
                pg.goto(srv.base + "/rieltor/" + frag, wait_until="load")
                settle(pg, 350)
                loc = pg.locator(target_sel)
                if not loc.count() or not loc.is_visible():
                    bad.append(f"M5 @{tag}: target {target_sel} missing for {frag}")
                else:
                    metrics = pg.evaluate(
                        """(sel) => {
                            const h = document.querySelector('header[data-chrome]');
                            const hb = h ? h.getBoundingClientRect().bottom : 0;
                            const el = document.querySelector(sel);
                            const r = el.getBoundingClientRect();
                            return {hb, top: r.top, bottom: r.bottom, ih: window.innerHeight};
                        }""",
                        target_sel,
                    )
                    if metrics["top"] < metrics["hb"] - 4 or metrics["top"] > metrics["ih"]:
                        bad.append(f"M5 @{tag}: {frag} target not in view below header: {metrics}")

            if errors:
                bad.append(f"browser @{tag}: JS/console errors: {errors[:4]}")
            if foreign:
                bad.append(f"browser @{tag}: foreign requests: {foreign[:4]}")
            c.close()
        br.close()
    return bad


def main() -> int:
    bad = check_static()
    bad.extend(check_browser())
    for line in bad:
        print(f"FAIL: {line}")
    print(f"MODERNIZACIYA_P1 status={'fail' if bad else 'ok'} failures={len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
