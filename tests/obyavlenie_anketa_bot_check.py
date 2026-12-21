#!/usr/bin/env python
"""Gate for the «Открыть бота MAX» button on /rieltor/obyavlenie-anketa.html (TZ-N).

    python tests/obyavlenie_anketa_bot_check.py [--shots DIR] [--html-file PATH]

Last line: ANKETA-BOT status=ok|fail checks=N
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from rieltor_tab_check import BOT, Served, settle  # noqa: E402

PAGE = "/rieltor/obyavlenie-anketa.html"
EXPECTED_HREF = f"{BOT}usl-obyavlenie-arenda"
EXPECTED_BTN_TEXT = "Открыть бота MAX"
EXPECTED_HINT = "Если чат с ботом уже открыт, просто вернитесь в него. Бот попросит анкету — вставьте ответы."
KIT_SERVICE_PY = Path("C:/Users/user/AppData/Local/RieltorGateway/kit-df97c40/operator/uslugi/services/obyavlenie_arenda.py")

REQ_DATA = {
    "city": "Тольятти",
    "rooms": ("pill", "1"),
    "area": "36",
    "floor": "5",
    "furniture": "Диван, шкаф, кухонный стол",
    "appliances": "Холодильник, стиральная машина",
    "who_people": "1–2 человека",
    "who_kids": ("pill_idx", 0),
    "who_pets": ("pill_idx", 0),
    "rent": "25000",
    "utilities": "По счётчикам",
    "deposit": ("pill", "100 %"),
    "commission": "Без комиссии",
}

ALL_DATA = {
    **REQ_DATA,
    "floors": "9",
    "transport": "Остановка Центральная, 5 мин пешком",
    "term": "От 11 месяцев, с продлением",
    "rules": "Не курить в квартире",
    "repair": "Косметический ремонт, чисто",
    "internet": "Проведён кабель, роутер есть",
    "workplace": "Письменный стол у окна",
    "view": "Во двор",
    "yard": "Тихий двор, парковка",
}

SPECIAL_DATA = {
    **ALL_DATA,
    "furniture": 'Диван «книжка»,\nшкаф-купе "Пакс"',
    "utilities": "Свет и вода по счётчикам,\nпримерно 2 500 ₽/мес",
    "commission": "0 ₽ — от собственника",
}


def git_base_html() -> str:
    return subprocess.check_output(
        ["git", "show", "20b81ba:rieltor/obyavlenie-anketa.html"],
        cwd=str(ROOT),
    ).decode("utf-8")


def open_page(
    br,
    base: str,
    width: int = 1440,
    height: int = 900,
    html_text: str | None = None,
    color_scheme: str = "light",
    deny_clipboard: bool = False,
):
    ctx = br.new_context(viewport={"width": width, "height": height}, locale="ru-RU", color_scheme=color_scheme)
    host = urlparse(base).netloc
    requests_log, foreign, errors, csp = [], [], [], []

    def handle_route(route):
        url = route.request.url
        parsed = urlparse(url)
        if parsed.netloc not in (host, "127.0.0.1", "localhost") and not parsed.netloc.startswith("127.0.0.1:") and not parsed.netloc.startswith("localhost:"):
            foreign.append(url)
            route.abort()
            return
        requests_log.append(parsed.path)
        if html_text is not None and parsed.path == PAGE:
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html_text)
            return
        route.continue_()

    ctx.route("**/*", handle_route)
    pg = ctx.new_page()
    pg.add_init_script(
        "document.addEventListener('securitypolicyviolation', e => { "
        "(window.__csp = window.__csp || []).push(e.violatedDirective + ' ' + e.blockedURI); });"
    )
    if deny_clipboard:
        pg.add_init_script(
            """Object.defineProperty(navigator, 'clipboard', {
              value: { writeText: () => Promise.reject(new Error('denied')) },
              configurable: true,
            });
            document.execCommand = () => false;"""
        )
    pg.on("pageerror", lambda e: errors.append(str(e)[:120]))
    pg.on("console", lambda m: errors.append("console:" + m.text[:120]) if m.type == "error" else None)
    return ctx, pg, requests_log, foreign, errors, csp


def fill_form(pg, data: dict):
    has_opt = any(k in data for k in ("floors", "transport", "term", "rules", "repair", "internet", "workplace", "view", "yard"))
    if has_opt:
        is_open = pg.eval_on_selector("#optBox", "e => e.open")
        if not is_open:
            pg.click("#optBox > summary")
    for k, v in data.items():
        if isinstance(v, tuple):
            kind, arg = v
            if kind == "pill":
                pg.click(f'#g-{k} .pill[data-val="{arg}"]')
            elif kind == "pill_idx":
                pg.locator(f"#g-{k} .pill").nth(arg).click()
        else:
            pg.fill(f"#in-{k}", v)


def submit_copy(pg) -> str:
    pg.click("#copyBtn")
    pg.wait_for_function("() => !document.getElementById('resultPanel').hidden", timeout=5000)
    return pg.eval_on_selector("#outBox", "e => e.value")


def precheck_in_subprocess(texts: list[str]) -> list[list[str]]:
    assert KIT_SERVICE_PY.exists(), f"kit service missing: {KIT_SERVICE_PY}"
    op_dir = str(KIT_SERVICE_PY.parents[2])
    code = (
        "import json, sys; "
        "sys.path.insert(0, sys.argv[1]); "
        "from uslugi.services.obyavlenie_arenda import precheck_text; "
        "texts = json.loads(sys.stdin.read()); "
        "print(json.dumps([precheck_text(t) for t in texts], ensure_ascii=False))"
    )
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, "-c", code, op_dir],
        input=json.dumps(texts, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    return json.loads(proc.stdout)


def run_checks(html_text: str, shots_dir: Path | None) -> tuple[bool, int]:
    base_html = git_base_html()
    results: list[tuple[str, bool, str]] = []
    captured_texts: list[str] = []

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
            # A1: hidden before copy, visible after with exact href, rel, text, hint
            def a1():
                ctx, pg, _, foreign, errors, _ = open_page(br, base, html_text=html_text)
                try:
                    pg.goto(base + PAGE, wait_until="load")
                    settle(pg, 200)
                    assert not pg.locator("#openBot").is_visible(), "#openBot visible before copy"
                    fill_form(pg, REQ_DATA)
                    submit_copy(pg)
                    pg.wait_for_function(
                        """() => {
                            const raw = localStorage.getItem('obyavlenie-anketa-v1-draft');
                            if (!raw) return false;
                            const d = JSON.parse(raw);
                            return Boolean(d && d.a && d.a.rent === '25000' && d.a.furniture);
                        }""",
                        timeout=3000,
                    )
                    bot = pg.locator("#openBot")
                    assert bot.is_visible(), "#openBot not visible after copy"
                    assert bot.inner_text().strip() == EXPECTED_BTN_TEXT, f"btn text={bot.inner_text()!r}"
                    assert bot.get_attribute("href") == EXPECTED_HREF, f"href={bot.get_attribute('href')!r}"
                    rel = (bot.get_attribute("rel") or "").split()
                    assert "noopener" in rel, f"rel={rel}"
                    hint = pg.locator("#resultPanel .bothint")
                    assert hint.is_visible() and hint.inner_text().strip() == EXPECTED_HINT, f"hint={hint.inner_text()!r}"
                    csp = pg.evaluate("window.__csp || []")
                    assert not foreign and not errors and not csp, f"foreign={foreign} errors={errors} csp={csp}"
                finally:
                    ctx.close()

            record("A1_visibility_and_link", a1)

            # A2: clipboard denied -> manual mode, #openBot visible, text selected
            def a2():
                ctx, pg, _, _, errors, _ = open_page(br, base, html_text=html_text, deny_clipboard=True)
                try:
                    pg.goto(base + PAGE, wait_until="load")
                    fill_form(pg, REQ_DATA)
                    submit_copy(pg)
                    pg.wait_for_function(
                        """() => {
                            const raw = localStorage.getItem('obyavlenie-anketa-v1-draft');
                            if (!raw) return false;
                            const d = JSON.parse(raw);
                            return Boolean(d && d.a && d.a.rent === '25000' && d.a.furniture);
                        }""",
                        timeout=3000,
                    )
                    assert pg.eval_on_selector("#resultPanel", "e => e.classList.contains('manual')"), "not manual mode"
                    assert pg.locator("#openBot").is_visible(), "#openBot not visible in manual mode"
                    assert pg.locator("#openBot").get_attribute("href") == EXPECTED_HREF
                    sel = pg.evaluate(
                        "() => { const b = document.getElementById('outBox'); "
                        "return {start: b.selectionStart, end: b.selectionEnd, len: b.value.length}; }"
                    )
                    assert sel["len"] > 0 and sel["start"] == 0 and sel["end"] == sel["len"], f"not selected: {sel}"
                    assert not errors
                finally:
                    ctx.close()

            record("A2_manual_clipboard_mode", a2)

            # A3: copied text identical byte-for-byte to 20b81ba on 3 datasets
            def a3():
                datasets = [("req", REQ_DATA), ("all", ALL_DATA), ("special", SPECIAL_DATA)]
                for tag, data in datasets:
                    ctx_cur, pg_cur, _, _, _, _ = open_page(br, base, html_text=html_text)
                    ctx_base, pg_base, _, _, _, _ = open_page(br, base, html_text=base_html)
                    try:
                        pg_cur.goto(base + PAGE, wait_until="load")
                        pg_base.goto(base + PAGE, wait_until="load")
                        fill_form(pg_cur, data)
                        fill_form(pg_base, data)
                        txt_cur = submit_copy(pg_cur)
                        txt_base = submit_copy(pg_base)
                        assert txt_cur == txt_base, f"dataset {tag} text mismatch"
                        captured_texts.append(txt_cur)
                    finally:
                        ctx_cur.close()
                        ctx_base.close()

            record("A3_copied_text_identical", a3)

            # A4: kit precheck_text accepts all 3 texts without remarks
            def a4():
                assert len(captured_texts) == 3, "A3 did not produce 3 texts"
                issues_list = precheck_in_subprocess(captured_texts)
                for idx, issues in enumerate(issues_list):
                    assert not issues, f"dataset {idx} precheck issues: {issues}"

            record("A4_bot_precheck_ok", a4)

            # A5: clicking #openBot does not erase localStorage draft
            def a5():
                ctx, pg, _, _, _, _ = open_page(br, base, html_text=html_text)
                try:
                    pg.goto(base + PAGE, wait_until="load")
                    fill_form(pg, REQ_DATA)
                    submit_copy(pg)
                    pg.wait_for_function(
                        """() => {
                            const raw = localStorage.getItem('obyavlenie-anketa-v1-draft');
                            if (!raw) return false;
                            const d = JSON.parse(raw);
                            return Boolean(d && d.a && d.a.rent === '25000' && d.a.furniture);
                        }""",
                        timeout=3000,
                    )
                    # Prevent actual external navigation while still firing click on #openBot
                    pg.eval_on_selector("#openBot", "a => a.addEventListener('click', e => e.preventDefault())")
                    pg.click("#openBot")
                    pg.reload(wait_until="load")
                    assert pg.input_value("#in-city") == REQ_DATA["city"], "city draft lost after reload"
                    assert pg.input_value("#in-rent") == REQ_DATA["rent"], "rent draft lost after reload"
                    assert pg.input_value("#in-furniture") == REQ_DATA["furniture"], "furniture draft lost after reload"
                finally:
                    ctx.close()

            record("A5_draft_preserved_on_click", a5)

            # A6: zero network requests except page itself, no answer values in href
            def a6():
                ctx, pg, reqs, foreign, _, _ = open_page(br, base, html_text=html_text)
                try:
                    pg.goto(base + PAGE, wait_until="load")
                    fill_form(pg, SPECIAL_DATA)
                    submit_copy(pg)
                    href = pg.locator("#openBot").get_attribute("href") or ""
                    assert href == EXPECTED_HREF, f"unexpected href: {href!r}"
                    for val in ("Тольятти", "25000", "Пакс", "счётчикам"):
                        assert val not in href, f"answer value {val!r} leaked in href"
                    non_page = [p for p in reqs if p not in (PAGE, "/favicon.ico")]
                    assert not non_page, f"unexpected requests: {non_page}"
                    assert not foreign, f"foreign requests: {foreign}"
                finally:
                    ctx.close()

            record("A6_no_network_no_leak", a6)

            # A7: widths 320, 390, 768, 1440 in light & dark themes, btn >= 44px, 0 errors/CSP, --shots
            def a7():
                if shots_dir:
                    shots_dir.mkdir(parents=True, exist_ok=True)
                for theme in ("light", "dark"):
                    for w in (320, 390, 768, 1440):
                        ctx, pg, _, foreign, errors, _ = open_page(
                            br, base, width=w, height=900, html_text=html_text, color_scheme=theme
                        )
                        try:
                            pg.goto(base + PAGE, wait_until="load")
                            fill_form(pg, REQ_DATA)
                            submit_copy(pg)
                            m = pg.evaluate(
                                """() => {
                                  const doc = document.documentElement;
                                  const btn = document.getElementById('openBot');
                                  const r = btn ? btn.getBoundingClientRect() : null;
                                  return {
                                    scrollW: doc.scrollWidth,
                                    clientW: doc.clientWidth,
                                    btnH: r ? r.height : 0,
                                  };
                                }"""
                            )
                            assert m["scrollW"] <= m["clientW"], f"{theme} w={w}: overflow {m['scrollW']} > {m['clientW']}"
                            assert m["btnH"] >= 44, f"{theme} w={w}: btn height {m['btnH']} < 44"
                            csp = pg.evaluate("window.__csp || []")
                            assert not foreign and not errors and not csp, f"{theme} w={w}: foreign={foreign} errors={errors} csp={csp}"
                            if shots_dir and w in (390, 1440):
                                pg.locator("#resultPanel").scroll_into_view_if_needed()
                                pg.screenshot(path=str(shots_dir / f"anketa_bot_{w}_{theme}.png"))
                        finally:
                            ctx.close()

            record("A7_responsive_themes_csp", a7)

            # A8: keyboard focusable and focus outline visible
            def a8():
                ctx, pg, _, _, _, _ = open_page(br, base, html_text=html_text)
                try:
                    pg.goto(base + PAGE, wait_until="load")
                    fill_form(pg, REQ_DATA)
                    submit_copy(pg)
                    pg.wait_for_function(
                        """() => {
                            const raw = localStorage.getItem('obyavlenie-anketa-v1-draft');
                            if (!raw) return false;
                            const d = JSON.parse(raw);
                            return Boolean(d && d.a && d.a.rent === '25000' && d.a.furniture);
                        }""",
                        timeout=3000,
                    )
                    pg.focus("#outBox")
                    pg.keyboard.press("Tab")
                    focused = pg.evaluate(
                        """() => {
                          const a = document.activeElement;
                          if (!a) return null;
                          const cs = getComputedStyle(a);
                          return {id: a.id, outlineStyle: cs.outlineStyle, outlineWidth: parseFloat(cs.outlineWidth || '0')};
                        }"""
                    )
                    assert focused and focused["id"] == "openBot", f"Tab did not reach #openBot: {focused}"
                    assert focused["outlineStyle"] != "none" and focused["outlineWidth"] > 0, f"focus not visible: {focused}"
                finally:
                    ctx.close()

            record("A8_keyboard_focus_visible", a8)
        finally:
            br.close()

    ok = all(r[1] for r in results)
    status = "ok" if ok else "fail"
    print(f"ANKETA-BOT status={status} checks={len(results)}")
    return ok, len(results)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", type=Path, default=None)
    ap.add_argument("--html-file", type=Path, default=ROOT / "rieltor" / "obyavlenie-anketa.html")
    args = ap.parse_args(argv)
    html_text = args.html_file.read_bytes().decode("utf-8")
    ok, _ = run_checks(html_text, args.shots)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
