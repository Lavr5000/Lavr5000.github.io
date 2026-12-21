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

KIT_ROOT = Path("C:/Users/user/AppData/Local/RieltorGateway/kit-df97c40")
KIT_USLUGI = KIT_ROOT / "catalog" / "uslugi.json"
KIT_TEXTS = KIT_ROOT / "operator" / "uslugi" / "texts.py"
SAMPLE_DIR = Path("C:/Users/user/.claude/plans/rieltor-razvitie/konveyer/B2-obyavlenie/run-20261219/S10-anketa-page")
SAMPLE_ANSWERS = SAMPLE_DIR / "sample-answers.txt"
SAMPLE_UNZIPPED = SAMPLE_DIR / "run-sample" / "result" / "unzipped"
SAMPLE_AD = SAMPLE_UNZIPPED / "01 Объявление.txt"
SAMPLE_FILES = ("01 Объявление.txt", "02 Объявление и подготовка.docx", "06 Памятка агенту.docx")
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
    v.pg.add_init_script(
        """(() => {
          window.__stepLog = [];
          const obs = new MutationObserver((muts) => {
            for (const m of muts) {
              for (const n of m.addedNodes) {
                if (n.nodeType === 1 && n.classList.contains('msg') && n.classList.contains('pl') && n.classList.contains('in')) {
                  const st = document.querySelector('#avd-steps .dstep.on');
                  const c = n.cloneNode(true);
                  c.querySelectorAll('.t').forEach(x => x.remove());
                  window.__stepLog.push({step: st ? st.dataset.s : null, text: c.textContent.trim()});
                }
              }
            }
          });
          const attach = () => {
            const target = document.getElementById('avd-screen') || document.body;
            if (target) obs.observe(target, {childList: true, subtree: true});
          };
          if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', attach);
          } else {
            attach();
          }
        })()"""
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
                            v.pg.wait_for_function(
                                "() => { const e = document.querySelector('#avd-screen .endcard'); "
                                "return e && parseFloat(getComputedStyle(e).opacity) >= 0.99; }",
                                timeout=5000,
                            )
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
                              const files = [...document.querySelectorAll('#avd-feed .file')].map(f => ({
                                name: (f.querySelector('b') || {}).textContent?.trim() || '',
                                meta: (f.querySelector('small') || {}).textContent?.trim() || '',
                              }));
                              const legal = document.querySelector('#avd-feed .legal');
                              const feed = document.getElementById('avd-feed');
                              const fr = feed.getBoundingClientRect();
                              const wideMsgs = [...document.querySelectorAll('#avd-feed .msg')].filter(m => {
                                const mr = m.getBoundingClientRect();
                                return mr.left < fr.left - 1 || mr.right > fr.right + 1;
                              }).length;
                              const fileOverflow = [];
                              for (const f of document.querySelectorAll('#avd-feed .file')) {
                                const msg = f.closest('.msg');
                                if (!msg) continue;
                                const mr = msg.getBoundingClientRect();
                                for (const child of f.querySelectorAll('b, small')) {
                                  const cr = child.getBoundingClientRect();
                                  if (cr.right > mr.right + 1) {
                                    fileOverflow.push(child.textContent.trim());
                                  }
                                }
                              }
                              return {
                                inMsgs, outMsgs, files, fileOverflow,
                                stepLog: window.__stepLog || [],
                                legal: legal ? legal.textContent.trim() : '',
                                wideMsgs,
                              };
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

                        # Verify file names and actual KB sizes from sample unzipped files
                        expected_kb = [max(1, round((SAMPLE_UNZIPPED / fn).stat().st_size / 1024)) for fn in SAMPLE_FILES]
                        assert [f["name"] for f in extracted["files"]] == list(SAMPLE_FILES), f"files={extracted['files']}"
                        for fobj, kb in zip(extracted["files"], expected_kb):
                            assert f"{kb} КБ" in fobj["meta"], f"size mismatch for {fobj['name']}: {fobj['meta']!r} expected {kb} КБ"

                        # Verify rail step for each bot bubble (intro=1, consent=4, ad=5)
                        step_by_prefix = [
                            ("Объявление о сдаче квартиры: 50 ₽.", "1"),
                            ("Заполните анкету на странице:", "1"),
                            ("Я соглашаюсь, что мои ответы", "4"),
                            ("1-к, 36 м²,", "5"),
                        ]
                        for prefix, exp_step in step_by_prefix:
                            hit = next((e for e in extracted["stepLog"] if e["text"].startswith(prefix)), None)
                            assert hit is not None, f"missing stepLog for {prefix!r} in {extracted['stepLog']!r}"
                            assert hit["step"] == exp_step, f"wrong step for {prefix!r}: got {hit['step']} expected {exp_step}"

                        # O3: field, bubbles, chips, file caption/name right edge
                        assert not bad_field, f"field overflow: {bad_field}"
                        assert not bad_chips, f"chips outside feed: {bad_chips}"
                        assert extracted["wideMsgs"] == 0, f"wide messages in feed: {extracted['wideMsgs']}"
                        assert not extracted["fileOverflow"], f"file text overflows .msg: {extracted['fileOverflow']}"

                        # O7: no errors, CSP, foreign
                        assert not v.errors and not v.csp and not v.foreign, (
                            f"errors={v.errors} csp={v.csp} foreign={v.foreign}"
                        )
                    finally:
                        v.close()

                record(f"O1_O2_O3_O7_{cname}", check_cfg)

            # O4: close by X, Escape, backdrop; reach step>=2 before closing; reopen starts at step 1 without old answers; focus returns on all 3
            def check_o4():
                v = open_demo_view(br, base, CONFIGS["1440"], on_js, demo_js=demo_text)
                try:
                    v.goto(PAGE)
                    btn = v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{TILE_ID}"] button.rl-btn-demo')
                    btn.scroll_into_view_if_needed()

                    def open_to_answers_and_close(closer):
                        btn.click()
                        v.pg.wait_for_selector("#avd-modal:not([hidden])")
                        if v.pg.locator("#avd-fast").is_visible():
                            v.pg.click("#avd-fast")
                        # Wait until client answers bubble (.msg.pl.out) appears (step >= 2)
                        v.pg.wait_for_selector("#avd-feed .msg.pl.out", timeout=15000)
                        closer()
                        v.pg.wait_for_selector("#avd-modal[hidden]", state="attached")
                        focused = v.pg.evaluate("() => document.activeElement && document.activeElement.className")
                        assert "rl-btn-demo" in (focused or ""), f"focus did not return: {focused!r}"

                    # 1) Close by X
                    open_to_answers_and_close(lambda: v.pg.click("#avd-close"))

                    # 2) Reopen -> starts fresh (no .msg.pl.out, step 1 active), then reach step 2 and close by Escape
                    btn.click()
                    v.pg.wait_for_selector("#avd-modal:not([hidden])")
                    assert v.pg.locator("#avd-feed .msg.pl.out").count() == 0, "old answers survived reopen after X"
                    assert v.pg.locator('#avd-steps .dstep[data-s="1"].on').count() == 1, "step 1 not active on reopen"
                    v.pg.wait_for_selector("#avd-feed .msg.pl.out", timeout=15000)
                    v.pg.keyboard.press("Escape")
                    v.pg.wait_for_selector("#avd-modal[hidden]", state="attached")
                    focused_esc = v.pg.evaluate("() => document.activeElement && document.activeElement.className")
                    assert "rl-btn-demo" in (focused_esc or ""), f"focus did not return after Escape: {focused_esc!r}"

                    # 3) Reopen -> starts fresh, reach step 2 and close by backdrop click
                    btn.click()
                    v.pg.wait_for_selector("#avd-modal:not([hidden])")
                    assert v.pg.locator("#avd-feed .msg.pl.out").count() == 0, "old answers survived reopen after Escape"
                    assert v.pg.locator('#avd-steps .dstep[data-s="1"].on').count() == 1, "step 1 not active on reopen"
                    v.pg.wait_for_selector("#avd-feed .msg.pl.out", timeout=15000)
                    v.pg.mouse.click(5, 5)
                    v.pg.wait_for_selector("#avd-modal[hidden]", state="attached")
                    focused_bg = v.pg.evaluate("() => document.activeElement && document.activeElement.className")
                    assert "rl-btn-demo" in (focused_bg or ""), f"focus did not return after backdrop: {focused_bg!r}"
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
