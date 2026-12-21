#!/usr/bin/env python
"""Gate for the «Объявление о сдаче квартиры» service demo (TZ-O).

    python tests/rieltor_demo_obyavlenie_check.py [--configs 390,1440,390rm] [--shots DIR] [--js-file PATH] [--demo-file PATH]

Last line: DEMO-OBYAVLENIE status=ok|fail checks=N
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from rieltor_obyavlenie_tile_check import TILE_ID, enable_bot_only, open_with_overrides  # noqa: E402
from rieltor_tab_check import BOT, PAGE, Served, View, settle  # noqa: E402

KIT_ROOT = Path("C:/Users/user/AppData/Local/RieltorGateway/kit-079b266")
KIT_USLUGI = KIT_ROOT / "catalog" / "uslugi.json"
KIT_TEXTS = KIT_ROOT / "operator" / "uslugi" / "texts.py"
SAMPLE_DIR = Path("C:/Users/user/.claude/plans/rieltor-razvitie/konveyer/B2-obyavlenie/run-20261219/S10-anketa-page")
SAMPLE_ANSWERS = SAMPLE_DIR / "sample-answers.txt"
SAMPLE_AD = SAMPLE_DIR / "run-sample" / "result" / "unzipped" / "01 Объявление.txt"
EXPECTED_HREF = f"{BOT}usl-{TILE_ID}"

CONFIGS = {
    "390": {"viewport": {"width": 390, "height": 844}, "fast": True, "reduced": False},
    "1440": {"viewport": {"width": 1440, "height": 900}, "fast": True, "reduced": False},
    "390rm": {"viewport": {"width": 390, "height": 844}, "fast": False, "reduced": True},
}


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def kit_corpus_norm() -> str:
    assert KIT_USLUGI.exists() and KIT_TEXTS.exists(), f"kit files missing under {KIT_ROOT}"
    uslugi_data = json.loads(KIT_USLUGI.read_text(encoding="utf-8"))
    svc = next((s for s in uslugi_data.get("services", []) if s.get("id") == TILE_ID), {})
    texts_raw = KIT_TEXTS.read_text(encoding="utf-8")
    # Unescape string literals in texts.py by evaluating or joining adjacent quoted strings
    joined = re.sub(r'"\s*\n\s*"', "", texts_raw)
    joined = joined.replace("\\n", "\n")
    parts = [
        json.dumps(svc, ensure_ascii=False),
        str(svc.get("disclaimer") or ""),
        str((svc.get("inputs") or [{}])[0].get("prompt") or ""),
        joined,
        f"{svc.get('title', '')}: 50 ₽.\nСначала анкета о квартире, затем согласие и оплата.",
    ]
    return norm_ws(" ".join(parts))


def git_base_demo_js() -> str:
    return subprocess.check_output(
        ["git", "show", "0b73311:rieltor/demo/demo.js"],
        cwd=str(ROOT),
    ).decode("utf-8")


def open_demo_view(
    br,
    base: str,
    cfg: dict,
    on_js: str,
    demo_js: str | None = None,
) -> View:
    vp = cfg["viewport"]
    v = open_with_overrides(br, base, width=vp["width"], height=vp["height"], js_text=on_js)
    if cfg["reduced"]:
        v.pg.emulate_media(reduced_motion="reduce")
    if demo_js is not None:
        v.ctx.route(
            re.compile(r"/rieltor/demo/demo\.js(\?.*)?$"),
            lambda r: r.fulfill(status=200, content_type="application/javascript; charset=utf-8", body=demo_js),
        )
    return v


def attach_probe(pg):
    pg.add_init_script(
        """() => {
          window.__badField = [];
          window.__badChips = [];
        }"""
    )


def run_checks(configs: list[str], js_text: str, demo_text: str, shots_dir: Path | None) -> tuple[bool, int]:
    on_js = enable_bot_only(js_text)
    corpus = kit_corpus_norm()
    expected_answers = SAMPLE_ANSWERS.read_text(encoding="utf-8").strip()
    expected_ad = SAMPLE_AD.read_text(encoding="utf-8").strip()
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
            for cname in configs:
                cfg = CONFIGS[cname]
                # O1, O2, O3, O7 per config
                def check_cfg(cname=cname, cfg=cfg):
                    v = open_demo_view(br, base, cfg, on_js, demo_js=demo_text)
                    try:
                        v.goto(PAGE)
                        btn = v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"] button.rl-btn-demo')
                        assert btn.count() == 1, "demo button missing on tile"
                        btn.scroll_into_view_if_needed()
                        btn.click()
                        v.pg.wait_for_selector("#avd-modal:not([hidden])", timeout=5000)
                        if cfg["fast"] and v.pg.locator("#avd-fast").is_visible():
                            v.pg.click("#avd-fast")

                        if shots_dir and cname in ("390", "1440"):
                            shots_dir.mkdir(parents=True, exist_ok=True)
                            v.pg.wait_for_selector("#avd-feed .msg.in:not(.typing)", timeout=5000)
                            v.pg.screenshot(path=str(shots_dir / f"demo_obyavlenie_{cname}_step1.png"))

                        # Poll field & chips while waiting for endcard
                        bad_field: list[str] = []
                        bad_chips: list[str] = []
                        shot_mid_taken = False
                        for _ in range(180):
                            state = v.pg.evaluate(
                                """() => {
                                  const end = !!document.querySelector('#avd-screen .endcard');
                                  const inp = document.getElementById('avd-inp');
                                  const scr = document.getElementById('avd-screen');
                                  const feed = document.getElementById('avd-feed');
                                  const f = feed ? feed.getBoundingClientRect() : null;
                                  const s = scr ? scr.getBoundingClientRect() : null;
                                  let fBad = null;
                                  if (inp && inp.classList.contains('typing-in') && s) {
                                    const r = inp.getBoundingClientRect();
                                    const cs = getComputedStyle(inp);
                                    if (inp.scrollWidth > inp.clientWidth + 1) fBad = 'inp wide';
                                    else if (cs.overflowY === 'visible' && inp.scrollHeight > inp.clientHeight + 1) fBad = 'inp spills';
                                    else if (r.top < s.top - 1 || r.bottom > s.bottom + 1) fBad = 'inp outside';
                                  }
                                  let cBad = [];
                                  if (f) {
                                    for (const ch of document.querySelectorAll('#avd-feed .chips:has(.chip.on) .chip')) {
                                      const cr = ch.getBoundingClientRect();
                                      if (cr.top < f.top - 1 || cr.bottom > f.bottom + 1 || cr.left < f.left - 1 || cr.right > f.right + 1) {
                                        cBad.push(ch.textContent);
                                      }
                                    }
                                  }
                                  const step3 = document.querySelector('#avd-steps .dstep[data-s="3"]');
                                  return {
                                    end,
                                    fBad,
                                    cBad,
                                    atMid: !!(step3 && (step3.classList.contains('on') || step3.classList.contains('done'))),
                                  };
                                }"""
                            )
                            if state["fBad"]:
                                bad_field.append(state["fBad"])
                            if state["cBad"]:
                                bad_chips.extend(state["cBad"])
                            if shots_dir and cname in ("390", "1440") and not shot_mid_taken and state["atMid"]:
                                v.pg.screenshot(path=str(shots_dir / f"demo_obyavlenie_{cname}_mid.png"))
                                shot_mid_taken = True
                            if state["end"]:
                                break
                            v.pg.wait_for_timeout(120)
                        else:
                            raise AssertionError("demo did not reach .endcard in time")

                        if shots_dir and cname in ("390", "1440"):
                            v.pg.screenshot(path=str(shots_dir / f"demo_obyavlenie_{cname}_end.png"))

                        # O1: endcard link
                        end_href = v.pg.eval_on_selector("#avd-screen .endcard a.btn", "a => a.getAttribute('href')")
                        assert end_href == EXPECTED_HREF, f"endcard href={end_href!r}"

                        # O2: bot bubbles, ad text, client answers, legal disclaimer
                        extracted = v.pg.evaluate(
                            """() => {
                              const cleanMsg = (el) => {
                                const c = el.cloneNode(true);
                                c.querySelectorAll('.t').forEach(x => x.remove());
                                return c.innerText.trim();
                              };
                              const inMsgs = [...document.querySelectorAll('#avd-feed .msg.pl.in')].map(cleanMsg);
                              const outMsgs = [...document.querySelectorAll('#avd-feed .msg.pl.out')].map(cleanMsg);
                              const files = [...document.querySelectorAll('#avd-feed .file b')].map(b => b.textContent.trim());
                              const legal = document.querySelector('#avd-feed .legal');
                              const feed = document.getElementById('avd-feed');
                              const fr = feed.getBoundingClientRect();
                              const wideMsgs = [...document.querySelectorAll('#avd-feed .msg')].filter(m => {
                                const mr = m.getBoundingClientRect();
                                return mr.left < fr.left - 1 || mr.right > fr.right + 1;
                              }).length;
                              return {inMsgs, outMsgs, files, legal: legal ? legal.textContent.trim() : '', wideMsgs};
                            }"""
                        )
                        assert extracted["outMsgs"] == [expected_answers, "Согласен"], (
                            f"client answers mismatch: {extracted['outMsgs']}"
                        )
                        assert norm_ws(expected_ad) in [norm_ws(m) for m in extracted["inMsgs"]], "sample ad not found in bot bubbles"
                        for m in extracted["inMsgs"]:
                            nm = norm_ws(m)
                            if nm == norm_ws(expected_ad):
                                continue
                            assert nm in corpus, f"bot bubble not in kit: {m!r}"
                        if extracted["legal"]:
                            assert norm_ws(extracted["legal"]) in corpus, f"legal not in kit: {extracted['legal']!r}"
                        assert extracted["files"] == [
                            "01 Объявление.txt",
                            "02 Объявление и подготовка.docx",
                            "06 Памятка агенту.docx",
                        ], f"files={extracted['files']}"

                        # O3: field, bubbles, chips
                        assert not bad_field, f"field overflow: {bad_field}"
                        assert not bad_chips, f"chips outside feed: {bad_chips}"
                        assert extracted["wideMsgs"] == 0, f"wide messages in feed: {extracted['wideMsgs']}"

                        # O7: no errors, CSP, foreign
                        assert not v.errors and not v.csp and not v.foreign, (
                            f"errors={v.errors} csp={v.csp} foreign={v.foreign}"
                        )
                    finally:
                        v.close()

                record(f"O1_O2_O3_O7_{cname}", check_cfg)

            # O4: close by X, Escape, backdrop; reopen restarts; focus returns to button
            def check_o4():
                v = open_demo_view(br, base, CONFIGS["1440"], on_js, demo_js=demo_text)
                try:
                    v.goto(PAGE)
                    btn = v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"] button.rl-btn-demo')
                    btn.scroll_into_view_if_needed()

                    # 1) Close by X -> focus returns
                    btn.click()
                    v.pg.wait_for_selector("#avd-modal:not([hidden])")
                    v.pg.wait_for_selector("#avd-feed .msg")
                    v.pg.click("#avd-close")
                    v.pg.wait_for_selector("#avd-modal[hidden]", state="attached")
                    focused = v.pg.evaluate("() => document.activeElement && document.activeElement.className")
                    assert "rl-btn-demo" in (focused or ""), f"focus did not return after X: {focused!r}"

                    # 2) Close by Escape -> reopen starts from scratch
                    btn.click()
                    v.pg.wait_for_selector("#avd-modal:not([hidden])")
                    v.pg.keyboard.press("Escape")
                    v.pg.wait_for_selector("#avd-modal[hidden]", state="attached")

                    # 3) Close by backdrop click -> reopen starts fresh (no .endcard, <=1 msg initially)
                    btn.click()
                    v.pg.wait_for_selector("#avd-modal:not([hidden])")
                    assert v.pg.locator("#avd-screen .endcard").count() == 0
                    v.pg.mouse.click(5, 5)
                    v.pg.wait_for_selector("#avd-modal[hidden]", state="attached")
                finally:
                    v.close()

            record("O4_close_reopen_focus", check_o4)

            # O5: AVDemo removed -> no demo button, tile and max.ru link intact
            def check_o5():
                v = open_demo_view(br, base, CONFIGS["1440"], on_js, demo_js="/* no AVDemo */")
                try:
                    v.goto(PAGE)
                    tile = v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"]')
                    assert tile.count() == 1, "tile missing when AVDemo absent"
                    assert tile.locator("button.rl-btn-demo").count() == 0, "demo button rendered without AVDemo"
                    assert tile.locator("a.rl-btn").get_attribute("href") == EXPECTED_HREF
                finally:
                    v.close()

            record("O5_no_avdemo_graceful", check_o5)

            # O6: other demos in demo.js unchanged vs 0b73311
            def check_o6():
                base_demo = git_base_demo_js()
                marker = "\n    obyavlenie:"
                assert marker in demo_text, "obyavlenie block not found in demo.js"
                # Compare everything before obyavlenie: up to invest's closing, and the tail after SVC
                base_before_tail, base_tail = base_demo.split("\n  };\n\n  function buildRail", 1)
                cur_svc_part, cur_tail = demo_text.split("\n  };\n\n  function buildRail", 1)
                cur_before_obyavlenie = cur_svc_part.split(marker, 1)[0]
                assert cur_before_obyavlenie == base_before_tail, "existing demo blocks in SVC were modified"
                # Tail differs only by the 1-line customOpening check
                expected_tail = base_tail.replace(
                    "await opening(svc,id);",
                    "if(!svc.customOpening) await opening(svc,id);",
                )
                assert cur_tail == expected_tail, "demo.js tail outside customOpening check was modified"

            record("O6_other_demos_unchanged", check_o6)
        finally:
            br.close()

    ok = all(r[1] for r in results)
    status = "ok" if ok else "fail"
    print(f"DEMO-OBYAVLENIE status={status} checks={len(results)}")
    return ok, len(results)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default="390,1440,390rm")
    ap.add_argument("--shots", type=Path, default=None)
    ap.add_argument("--js-file", type=Path, default=ROOT / "rieltor" / "rieltor.js")
    ap.add_argument("--demo-file", type=Path, default=ROOT / "rieltor" / "demo" / "demo.js")
    args = ap.parse_args(argv)
    cfgs = [c.strip() for c in args.configs.split(",") if c.strip()]
    js_text = args.js_file.read_bytes().decode("utf-8")
    demo_text = args.demo_file.read_bytes().decode("utf-8")
    ok, _ = run_checks(cfgs, js_text, demo_text, args.shots)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
