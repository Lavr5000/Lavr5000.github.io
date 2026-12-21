#!/usr/bin/env python
"""Gate for the bot-only «Объявление о сдаче квартиры» tile on /rieltor/ (TZ-L).

    python tests/rieltor_obyavlenie_tile_check.py [--shots DIR] [--js-file PATH]

Last line: RIELTOR-OBYAVLENIE status=ok|fail checks=N
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from rieltor_tab_check import BOT, PAGE, Served, View, catalog, parse_catalog_js, read  # noqa: E402

KIT_USLUGI_JSON = Path("C:/Users/user/AppData/Local/RieltorGateway/kit-df97c40/catalog/uslugi.json")
TILE_ID = "obyavlenie-arenda"
EXPECTED_TITLE = "Объявление о сдаче квартиры"
EXPECTED_NOTE = (
    "Заполните анкету о квартире — бот пришлёт текст объявления для Авито и ЦИАН "
    "и памятку по полям. Анкету бот проверит до оплаты."
)
EXPECTED_BTN = "Заказать в боте MAX"
EXPECTED_HREF = f"{BOT}usl-{TILE_ID}"


def git_base_rieltor_js() -> str:
    out = subprocess.check_output(
        ["git", "show", "20b81ba:rieltor/rieltor.js"],
        cwd=str(ROOT),
    )
    return out.decode("utf-8")


def disable_bot_only(js_text: str) -> str:
    updated, n = re.subn(r"^(\s*on\s*:\s*)(?:false|true)\b", r"\1false", js_text, count=1, flags=re.M)
    assert n == 1, "BOT_ONLY.on not found in rieltor.js"
    return updated


def enable_bot_only(js_text: str) -> str:
    updated, n = re.subn(r"^(\s*on\s*:\s*)(?:false|true)\b", r"\1true", js_text, count=1, flags=re.M)
    assert n == 1, "BOT_ONLY.on not found in rieltor.js"
    return updated


def catalog_override_js(cat_obj: dict) -> str:
    return read("uslugi.catalog.js") + "\nwindow.USLUGI_CATALOG = " + json.dumps(cat_obj, ensure_ascii=False) + ";\n"


def open_with_overrides(
    br,
    base: str,
    width: int = 1440,
    height: int = 900,
    js_text: str | None = None,
    cat_text: str | None = None,
    color_scheme: str | None = None,
) -> View:
    v = View(br, base, width=width, height=height, cat_text=cat_text)
    if color_scheme:
        v.pg.emulate_media(color_scheme=color_scheme)
    if js_text is not None:
        v.ctx.route(
            re.compile(r"/rieltor/rieltor\.js(\?.*)?$"),
            lambda r: r.fulfill(status=200, content_type="application/javascript; charset=utf-8", body=js_text),
        )
    return v


def section_order(v: View) -> list[dict]:
    return v.pg.evaluate(
        """() => {
          const out = [];
          let sec = null;
          for (const el of document.querySelectorAll('#uslugi-tiles > *')) {
            if (el.tagName === 'H2') {
              sec = el.dataset.section || el.textContent.trim();
            } else if (el.classList.contains('rl-tile')) {
              out.push({
                sec: sec,
                id: el.dataset.uslugiId || null,
                stub: el.classList.contains('rl-tile--stub'),
                kind: el.dataset.kind || null,
                enabled: el.dataset.enabled || null,
              });
            }
          }
          return out;
        }"""
    )


def run_checks(js_text: str, shots_dir: Path | None) -> tuple[bool, int]:
    base_js = git_base_rieltor_js()
    on_js = enable_bot_only(js_text)
    results: list[tuple[str, bool, str]] = []

    def record(name: str, fn):
        try:
            fn()
            results.append((name, True, ""))
            print(f"  ok   {name}")
        except Exception as exc:
            results.append((name, False, str(exc)))
            print(f"  FAIL {name}: {exc}")

    with Served(None, ROOT) as srv, sync_playwright() as pw:
        base = srv.base
        br = pw.chromium.launch(headless=True)
        try:
            # T1: on: false copy -> identical innerHTML to 20b81ba and identical bytes above var frag;
            def t1():
                marker = "var frag;"
                assert marker in js_text and marker in base_js, "var frag; missing"
                assert js_text.split(marker, 1)[0] == base_js.split(marker, 1)[0], "code above var frag; differs"
                assert re.search(r"^\s*on\s*:\s*true\b", js_text, flags=re.M), "BOT_ONLY.on must be true in release"
                off_js = disable_bot_only(js_text)
                v_cur = open_with_overrides(br, base, js_text=off_js)
                v_base = open_with_overrides(br, base, js_text=base_js)
                try:
                    v_cur.goto(PAGE)
                    v_base.goto(PAGE)
                    html_cur = v_cur.pg.eval_on_selector("#uslugi-tiles", "e => e.innerHTML")
                    html_base = v_base.pg.eval_on_selector("#uslugi-tiles", "e => e.innerHTML")
                    assert html_cur == html_base, "innerHTML differs when BOT_ONLY.on is false"
                    assert not v_cur.errors and not v_cur.csp, f"errors={v_cur.errors} csp={v_cur.csp}"
                finally:
                    v_cur.close()
                    v_base.close()

            record("T1_off_identical", t1)

            # T2: on: true -> exactly one tile at end of Аренда before stub, neighbors unchanged
            def t2():
                v_base = open_with_overrides(br, base, js_text=base_js)
                v_on = open_with_overrides(br, base, js_text=on_js)
                try:
                    v_base.goto(PAGE)
                    v_on.goto(PAGE)
                    base_seq = section_order(v_base)
                    on_seq = section_order(v_on)
                    matches = [x for x in on_seq if x["id"] == TILE_ID]
                    assert len(matches) == 1, f"expected 1 tile, got {len(matches)}"
                    m = matches[0]
                    assert m["sec"] == "arenda" and m["kind"] == "service" and m["enabled"] == "1", f"bad attrs: {m}"
                    arenda_on = [x for x in on_seq if x["sec"] == "arenda"]
                    assert len(arenda_on) >= 2, f"arenda too short: {arenda_on}"
                    if arenda_on[-1]["stub"]:
                        assert arenda_on[-2]["id"] == TILE_ID, f"not before stub: {arenda_on}"
                    else:
                        assert arenda_on[-1]["id"] == TILE_ID, f"not at end of arenda: {arenda_on}"
                    filtered = [x for x in on_seq if x["id"] != TILE_ID]
                    assert filtered == base_seq, "other tiles or order changed"
                finally:
                    v_base.close()
                    v_on.close()

            record("T2_on_placement", t2)

            # T3: exact copy, price 50 ₽, max.ru link, no form/input/Оплатить, and hidden if non-max link
            def t3():
                v = open_with_overrides(br, base, js_text=on_js)
                try:
                    v.goto(PAGE)
                    info = v.pg.evaluate(
                        """(tid) => {
                          const el = document.querySelector('#uslugi-tiles > [data-uslugi-id="' + tid + '"]');
                          if (!el) return null;
                          const h3 = el.querySelector('h3.rl-title');
                          const note = el.querySelector('p.rl-note');
                          const price = el.querySelector('.rl-price');
                          const links = [...el.querySelectorAll('a')].map(a => ({
                            text: a.textContent.trim(),
                            href: a.getAttribute('href'),
                            rel: a.getAttribute('rel') || '',
                            cls: a.className,
                          }));
                          return {
                            title: h3 ? h3.textContent.trim() : null,
                            note: note ? note.textContent.trim() : null,
                            price: price ? price.textContent.replace(/\\u00a0/g, ' ').trim() : null,
                            links: links,
                            forms: el.querySelectorAll('form').length,
                            inputs: el.querySelectorAll('input').length,
                            buttons: el.querySelectorAll('button').length,
                            demoButtons: el.querySelectorAll('button.rl-btn-demo').length,
                            text: el.innerText,
                          };
                        }""",
                        TILE_ID,
                    )
                    assert info is not None, "tile not rendered"
                    assert info["title"] == EXPECTED_TITLE, f"title={info['title']!r}"
                    assert info["note"] == EXPECTED_NOTE, f"note={info['note']!r}"
                    assert info["price"] == "50 ₽", f"price={info['price']!r}"
                    assert len(info["links"]) == 1, f"links={info['links']}"
                    lnk = info["links"][0]
                    assert lnk["text"] == EXPECTED_BTN, f"btn={lnk['text']!r}"
                    assert lnk["href"] == EXPECTED_HREF, f"href={lnk['href']!r}"
                    assert "noopener" in lnk["rel"].split(), f"rel={lnk['rel']!r}"
                    assert "btn-pay" in lnk["cls"].split() and "rl-btn" in lnk["cls"].split(), f"cls={lnk['cls']!r}"
                    assert info["forms"] == 0 and info["inputs"] == 0, f"extra controls: {info}"
                    assert info["buttons"] == 1 and info["demoButtons"] == 1, f"expected 1 demo button: {info}"
                    assert "Оплатить" not in info["text"], "unexpected Оплатить in tile"
                finally:
                    v.close()

                # Also verify non-max.ru bot_link_prefix suppresses the tile
                cat_bad = copy.deepcopy(catalog())
                cat_bad["bot_link_prefix"] = "https://example.com/?start="
                cat_bad_js = catalog_override_js(cat_bad)
                v_bad = open_with_overrides(br, base, js_text=on_js, cat_text=cat_bad_js)
                try:
                    v_bad.goto(PAGE)
                    count = v_bad.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"]').count()
                    assert count == 0, f"tile rendered with non-max link: {count}"
                finally:
                    v_bad.close()

            record("T3_copy_link_no_form", t3)

            # T4: price_kop in JS matches kit uslugi.json (FAIL if missing)
            def t4():
                assert KIT_USLUGI_JSON.exists(), f"kit catalog missing: {KIT_USLUGI_JSON}"
                kit_data = json.loads(KIT_USLUGI_JSON.read_text(encoding="utf-8"))
                svc = next((s for s in kit_data.get("services", []) if s.get("id") == TILE_ID), None)
                assert svc is not None, f"{TILE_ID} not found in {KIT_USLUGI_JSON}"
                m = re.search(r"price_kop\s*:\s*(\d+)", js_text)
                assert m, "price_kop not found in rieltor.js"
                js_kop = int(m.group(1))
                assert js_kop == int(svc["price_kop"]), f"price_kop mismatch: js={js_kop} kit={svc['price_kop']}"

            record("T4_kit_price_match", t4)

            # T5: service added to cat.services -> only one card, from catalog
            def t5():
                cat_dup = copy.deepcopy(catalog())
                cat_dup["services"].append({
                    "id": TILE_ID,
                    "title": EXPECTED_TITLE,
                    "price_kop": 5000,
                    "enabled": True,
                })
                cat_dup_js = catalog_override_js(cat_dup)
                v = open_with_overrides(br, base, js_text=on_js, cat_text=cat_dup_js)
                try:
                    v.goto(PAGE)
                    tiles = v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"]')
                    assert tiles.count() == 1, f"expected 1 catalog tile, got {tiles.count()}"
                    # Catalog tile has button.rl-btn-pay, bot-only does not
                    pay_btns = tiles.first.locator("button.rl-btn-pay").count()
                    assert pay_btns == 1, f"expected catalog tile with pay button, got {pay_btns}"
                finally:
                    v.close()

            record("T5_no_duplicate_with_catalog", t5)

            # T6: throw inside BOT_ONLY construction -> tile absent, other tiles intact, data-build=ok
            def t6():
                broken_js = on_js.replace(
                    "function buildBotOnlyTile() {",
                    "function buildBotOnlyTile() { throw new Error('boom');",
                    1,
                )
                assert broken_js != on_js, "failed to inject throw in buildBotOnlyTile"
                v = open_with_overrides(br, base, js_text=broken_js)
                try:
                    v.goto(PAGE)
                    build_attr = v.pg.get_attribute("#uslugi-tiles", "data-build")
                    assert build_attr == "ok", f"data-build={build_attr!r}"
                    assert v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"]').count() == 0
                    assert v.pg.locator("#uslugi-tiles > [data-uslugi-id]").count() >= 5
                    assert not v.errors and not v.csp, f"errors={v.errors} csp={v.csp}"
                finally:
                    v.close()

            record("T6_error_isolation", t6)

            # T7: responsive widths 320, 390, 768, 1440 + optional screenshots
            def t7():
                if shots_dir:
                    shots_dir.mkdir(parents=True, exist_ok=True)
                for w in (320, 390, 768, 1440):
                    v = open_with_overrides(br, base, width=w, height=900, js_text=on_js, color_scheme="light")
                    try:
                        v.goto(PAGE)
                        metrics = v.pg.evaluate(
                            """(tid) => {
                              const doc = document.documentElement;
                              const el = document.querySelector('#uslugi-tiles > [data-uslugi-id="' + tid + '"]');
                              const btn = el ? el.querySelector('a.rl-btn') : null;
                              const r = btn ? btn.getBoundingClientRect() : null;
                              return {
                                scrollW: doc.scrollWidth,
                                clientW: doc.clientWidth,
                                btnH: r ? r.height : 0,
                              };
                            }""",
                            TILE_ID,
                        )
                        assert metrics["scrollW"] <= metrics["clientW"], (
                            f"w={w}: overflow {metrics['scrollW']} > {metrics['clientW']}"
                        )
                        assert metrics["btnH"] >= 44, f"w={w}: btn height {metrics['btnH']} < 44"
                        assert not v.errors and not v.csp, f"w={w}: errors={v.errors} csp={v.csp}"
                        if shots_dir and w in (390, 1440):
                            v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"]').scroll_into_view_if_needed()
                            v.pg.screenshot(path=str(shots_dir / f"obyavlenie_{w}_light.png"))
                    finally:
                        v.close()
                if shots_dir:
                    for w in (390, 1440):
                        v = open_with_overrides(br, base, width=w, height=900, js_text=on_js, color_scheme="dark")
                        try:
                            v.goto(PAGE)
                            v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"]').scroll_into_view_if_needed()
                            v.pg.screenshot(path=str(shots_dir / f"obyavlenie_{w}_dark.png"))
                        finally:
                            v.close()

            record("T7_layout_csp_errors", t7)

            # T8: /rieltor/#obyavlenie-arenda -> tile visible in viewport
            def t8():
                v = open_with_overrides(br, base, width=1440, height=900, js_text=on_js)
                try:
                    v.goto(f"{PAGE}#{TILE_ID}")
                    rect = v.pg.evaluate(
                        """(tid) => {
                          const el = document.querySelector('#uslugi-tiles > [data-uslugi-id="' + tid + '"]');
                          if (!el) return null;
                          const r = el.getBoundingClientRect();
                          return {top: r.top, bottom: r.bottom, vh: window.innerHeight};
                        }""",
                        TILE_ID,
                    )
                    assert rect is not None, "tile not found"
                    assert rect["top"] < rect["vh"] and rect["bottom"] > 0, f"not in viewport: {rect}"
                finally:
                    v.close()

            record("T8_hash_scroll", t8)
        finally:
            br.close()

    ok = all(r[1] for r in results)
    status = "ok" if ok else "fail"
    print(f"RIELTOR-OBYAVLENIE status={status} checks={len(results)}")
    return ok, len(results)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path, default=None)
    ap.add_argument("--js-file", type=Path, default=ROOT / "rieltor" / "rieltor.js")
    args = ap.parse_args(argv)
    js_text = args.js_file.read_bytes().decode("utf-8")
    ok, _ = run_checks(js_text, args.shots)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
