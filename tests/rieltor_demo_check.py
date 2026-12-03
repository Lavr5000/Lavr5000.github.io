#!/usr/bin/env python
"""Gate D of the service demos on /rieltor/ (TZ-OKNO-DEMO-ARENDA-2026-12-03): the scripted MAX chats behave like the bot.

    python tests/rieltor_demo_check.py                 # the working tree
    python tests/rieltor_demo_check.py --ref a741c88   # a commit (the red run: the page before the fix)
    options: --only arenda,invest (scenario keys), --configs 390,1440,390rm

The test serves the files itself (a local threaded server; with --ref the files come from `git archive <ref>`), every
request that does not go to the own server is aborted and counted. For each config (390x844 and 1440x900 with
«Быстрее», 390x844 with prefers-reduced-motion) every demo is opened from its tile and played to the end card:
  D1  every tile of the eight services (sale and rent) carries the «Демонстрация услуги» button;
  D2  every set of answer buttons is fully inside the visible chat (#avd-feed) at the moment of the press (and when it
      stays without a press): the client sees the buttons before one is chosen;
  D3  the message field never spills: no horizontal overflow, the text either fits or scrolls inside the field
      (overflow-y not visible), the field stays inside the phone screen;
  D4  the questions that have buttons in the bot (kit-cf43393, catalog `choice` + the dialog buttons) are answered by a
      button, the free-text questions by typing; every listed question of the scenario occurs;
  D5  no page error, no console error, no foreign request.
Exit codes: 0 - all passed; 1 - a check failed (ids printed); 2 - the environment is broken.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import subprocess
import sys
import tarfile
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# the tile id -> the demo key of rieltor.js DEMO_KEY
TILES = {"spravka-cena": "spravka", "yurproverka": "yur", "foto-plan": "foto", "dkp": "dkp", "predv-dkp": "pdkp",
         "yurproverka-arenda": "yurar", "arenda": "arenda", "invest-podbor": "invest"}

# D4: the bot's questions by their opening words. CHOICE - the bot shows buttons; FREE - the client types the answer.
# Every listed question must occur in its scenario (the opening menu «Здравствуйте!» is in every one).
CHOICE = {
    "spravka": ["Что оцениваем?", "Какой ремонт в объекте?", "Что важнее для покупателя?"],
    "yur": [],
    "foto": ["Файлы получены.", "Стиль ремонта"],
    "dkp": [],
    "pdkp": [],
    "yurar": ["Файл получен."],
    "arenda": ["Файл получен."],
    "invest": ["Принято квартир:", "Срок владения", "Когда сдавать", "Что в конце срока", "Налог со сдачи"],
}
FREE = {
    "spravka": ["Напишите вашу цену"],
    "yur": [],
    "foto": [],
    "dkp": ["Стороны сделки", "Банк и ипотека", "Цена и порядок расчётов"],
    "pdkp": ["Стороны сделки", "Банк и ипотека", "Цена и расчёты", "Когда подписать", "Что остаётся в квартире"],
    "yurar": ["Проект договора найма", "Что именно проверить"],
    "arenda": ["Кто сдаёт", "Срок (с какого", "Сколько комнат"],
    "invest": ["В каком городе квартиры?", "Квартиры — каждая с новой строки", "Бюджет покупки", "Расходы, которые",
               "Свои ориентиры аренды"],
}

CONFIGS = {
    "390": {"viewport": {"width": 390, "height": 844}, "fast": True, "reduced": False},
    "1440": {"viewport": {"width": 1440, "height": 900}, "fast": True, "reduced": False},
    "390rm": {"viewport": {"width": 390, "height": 844}, "fast": False, "reduced": True},
}

# the page-side recorder: bot lines, client answers and how they were made, the buttons' place at the press, the field
PROBE = r"""
(() => {
  const ev = window.__ev = []; window.__fieldBad = []; let via = null, chipsSeen = false;
  const inBox = (r, f) => r.top >= f.top - 1 && r.bottom <= f.bottom + 1 && r.left >= f.left - 1 && r.right <= f.right + 1;
  function checkChips(c, why) {
    const feed = document.getElementById('avd-feed'); const f = feed.getBoundingClientRect();
    const bad = [...c.querySelectorAll('.chip')].filter(b => !inBox(b.getBoundingClientRect(), f)).map(b => b.textContent);
    ev.push({k: 'chips', why, labels: [...c.querySelectorAll('.chip')].map(b => b.textContent), bad});
  }
  function checkField() {
    const inp = document.getElementById('avd-inp'), scr = document.getElementById('avd-screen');
    if (!inp || !inp.classList.contains('typing-in')) return;
    const cs = getComputedStyle(inp), r = inp.getBoundingClientRect(), s = scr.getBoundingClientRect();
    const why = [];
    if (inp.scrollWidth > inp.clientWidth + 1) why.push('wide ' + inp.scrollWidth + '>' + inp.clientWidth);
    if (cs.overflowY === 'visible' && inp.scrollHeight > inp.clientHeight + 1) why.push('spills ' + inp.scrollHeight + '>' + inp.clientHeight);
    if (r.top < s.top - 1 || r.bottom > s.bottom + 1) why.push('outside the screen');
    if (why.length && window.__fieldBad.length < 20) window.__fieldBad.push(why.join(', ') + ' :: ' + inp.textContent.slice(0, 40));
  }
  function text(m) { const c = m.cloneNode(true); c.querySelectorAll('.t').forEach(x => x.remove()); return c.textContent.trim(); }
  function attach() {
    const feed = document.getElementById('avd-feed'), inp = document.getElementById('avd-inp');
    if (!feed || !inp) return setTimeout(attach, 50);
    new MutationObserver(ms => {
      for (const m of ms) {
        if (m.type === 'attributes') {
          const t = m.target;
          if (t.classList.contains('chip') && t.classList.contains('tap') && !(m.oldValue || '').includes('tap')) {
            via = 'chip'; checkChips(t.parentElement, 'press');
          }
          if (t.classList.contains('chips') && t.classList.contains('idle') && !(m.oldValue || '').includes('idle')) checkChips(t, 'idle');
          continue;
        }
        for (const n of m.addedNodes) {
          if (n.nodeType !== 1) continue;
          if (n.classList.contains('chips')) chipsSeen = true;
          if (!n.classList.contains('msg') || n.classList.contains('typing') || n.classList.contains('sys')) continue;
          if (n.classList.contains('out')) {
            if (n.classList.contains('media') || n.querySelector('.files')) { ev.push({k: 'file'}); via = null; continue; }
            ev.push({k: 'out', text: text(n), via: via || 'none'}); via = null;
          } else if (n.classList.contains('in') && !n.classList.contains('media') && !n.querySelector('.files,.prog,.stat,.chk,.price,.scale')) {
            ev.push({k: 'bot', text: text(n)});
          }
        }
      }
    }).observe(feed, {childList: true, subtree: true, attributes: true, attributeFilter: ['class'], attributeOldValue: true});
    new MutationObserver(ms => {
      for (const m of ms) if (m.type === 'attributes' && inp.classList.contains('typing-in') && via !== 'chip') via = 'type';
      checkField();
    }).observe(inp, {childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ['class']});
    (function tick() { checkField(); requestAnimationFrame(tick); })();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', attach); else attach();
})();
"""


def serve_dir(ref: str | None) -> Path:
    if not ref:
        return REPO
    tmp = Path(tempfile.mkdtemp(prefix="demo-check-"))
    data = subprocess.run(["git", "-C", str(REPO), "archive", "--format=tar", ref], capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        tf.extractall(tmp, filter="data")
    return tmp


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def analyse(key: str, ev: list, field_bad: list) -> list[str]:
    fails = []
    for e in ev:
        if e["k"] == "chips" and e["bad"]:
            fails.append(f"D2 {key}: buttons outside the visible chat at the {e['why']}: {e['bad'][:4]}")
    if field_bad:
        fails.append(f"D3 {key}: the message field spills: {field_bad[:3]}")
    seen = {p: 0 for p in CHOICE[key] + FREE[key]}
    for i, e in enumerate(ev):
        if e["k"] != "bot":
            continue
        nxt = next((x for x in ev[i + 1:] if x["k"] in ("out", "file", "bot")), None)
        for p in CHOICE[key]:
            if e["text"].startswith(p):
                seen[p] += 1
                if not nxt or nxt["k"] != "out" or nxt["via"] != "chip":
                    fails.append(f"D4 {key}: «{p}» is answered by {nxt and (nxt.get('via') or nxt['k'])}, the bot has buttons")
        for p in FREE[key]:
            if e["text"].startswith(p):
                seen[p] += 1
                if not nxt or nxt["k"] != "out" or nxt["via"] != "type":
                    fails.append(f"D4 {key}: «{p}» is answered by {nxt and (nxt.get('via') or nxt['k'])}, the bot takes free text")
    for p, n in seen.items():
        if not n:
            fails.append(f"D4 {key}: the bot question «{p}» is missing")
    first = next((e for e in ev if e["k"] == "out"), None)
    if not first or first["via"] != "chip":
        fails.append(f"D4 {key}: the service is not chosen with a menu button")
    return fails


async def run_config(pw, base: str, name: str, keys: list[str], out: list[str], foreign: list[str]) -> None:
    cfg = CONFIGS[name]
    browser = await pw.chromium.launch()
    ctx = await browser.new_context(viewport=cfg["viewport"], reduced_motion="reduce" if cfg["reduced"] else "no-preference")
    await ctx.add_init_script(PROBE)

    async def gate(route):
        if route.request.url.startswith(base):
            await route.continue_()
        else:
            foreign.append(route.request.url)
            await route.abort()
    await ctx.route("**/*", gate)
    page = await ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    await page.goto(base + "/rieltor/", wait_until="load")
    await page.wait_for_selector("#uslugi-tiles[data-build]", timeout=15000)
    if name == "1440":
        for tid in TILES:
            n = await page.locator(f'[data-uslugi-id="{tid}"] .rl-btn-demo').count()
            if n != 1:
                out.append(f"D1 {tid}: the tile has {n} «Демонстрация услуги» buttons")
    for key in keys:
        tid = next(t for t, k in TILES.items() if k == key)
        btn = page.locator(f'[data-uslugi-id="{tid}"] .rl-btn-demo')
        if not await btn.count():
            out.append(f"D4 {key} [{name}]: no demo to play")
            continue
        await page.evaluate("window.__ev.length = 0; window.__fieldBad.length = 0")
        await btn.scroll_into_view_if_needed()
        await btn.click()
        if cfg["fast"]:
            await page.evaluate("document.getElementById('avd-fast').click()")   # the rail is hidden on a phone
        try:
            await page.wait_for_selector(".avdemo .endcard", timeout=240000)
        except Exception:                                                       # noqa: BLE001
            out.append(f"D4 {key} [{name}]: the demo did not reach its end card")
        ev = await page.evaluate("window.__ev")
        fb = await page.evaluate("window.__fieldBad")
        out.extend(f"{x} [{name}]" for x in analyse(key, ev, fb))
        await page.evaluate("document.getElementById('avd-close').click()")
        print(f"  played {key:8} [{name}]: {sum(1 for e in ev if e['k'] == 'chips')} button sets, "
              f"{sum(1 for e in ev if e['k'] == 'out')} answers", flush=True)
    out.extend(f"D5 [{name}]: {e[:160]}" for e in errors)
    await browser.close()


async def main_async(args) -> int:
    from playwright.async_api import async_playwright
    root = serve_dir(args.ref)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(root)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    keys = args.only.split(",") if args.only else list(CHOICE)
    out: list[str] = []
    foreign: list[str] = []
    print(f"rieltor_demo_check: {'ref ' + args.ref if args.ref else 'working tree'} at {base}", flush=True)
    async with async_playwright() as pw:
        await asyncio.gather(*(run_config(pw, base, c, keys, out, foreign) for c in args.configs.split(",")))
    srv.shutdown()
    out.extend(f"D5 foreign request: {u}" for u in sorted(set(foreign))[:10])
    for line in out:
        print("  FAIL " + line)
    print("RESULT", "FAIL" if out else "PASS", f"({len(out)} failures)")
    return 1 if out else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref")
    ap.add_argument("--only")
    ap.add_argument("--configs", default="390,1440,390rm")
    args = ap.parse_args()
    try:
        return asyncio.run(main_async(args))
    except subprocess.CalledProcessError as e:
        print("ENV:", e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
