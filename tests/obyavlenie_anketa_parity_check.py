#!/usr/bin/env python
"""Parity gate: /rieltor/obyavlenie-anketa.html vs bot precheck_text (TZ-S).

    python -B tests/obyavlenie_anketa_parity_check.py [--audit] [--shots DIR] [--html-file PATH]

Last line: ANKETA-PARITY status=ok|fail checks=N
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import os
import random
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from rieltor_tab_check import Served, settle  # noqa: E402

PAGE = "/rieltor/obyavlenie-anketa.html"
KIT_SERVICE_PY = Path("C:/Users/user/AppData/Local/RieltorGateway/kit-df97c40/operator/uslugi/services/obyavlenie_arenda.py")
KIT_OP = KIT_SERVICE_PY.parents[2]
if str(KIT_OP) not in sys.path:
    sys.path.insert(0, str(KIT_OP))

from uslugi.services import obyavlenie_arenda as bot_svc  # noqa: E402

BASE_DATA = {
    "city": "Тольятти",
    "rooms": ("pill", "1"),
    "area": "36",
    "floor": "5",
    "floors": "9",
    "furniture": "диван, кровать, шкаф",
    "appliances": "холодильник, стиральная машина",
    "transport": "остановка Центральная, 5 мин пешком",
    "who_people": "1–2 человека",
    "who_kids": ("pill", "да"),
    "who_pets": ("pill", "нет"),
    "rent": "25000",
    "utilities": "наниматель по счётчикам, около 3 000",
    "deposit": ("pill", "50 %"),
    "commission": "нет",
    "term": "11 месяцев с продлением",
    "rules": "курение нельзя",
    "repair": "косметический ремонт",
    "internet": "Wi-Fi 100 Мбит/с",
    "workplace": "письменный стол у окна",
    "view": "на Волгу",
    "yard": "тихий двор",
}

# Intentional Type-B cases: page blocks even though bot would accept (or strip_contacts would clean).
INTENTIONAL_B_REASONS = {
    "contact_phone_in_field": "страница останавливает телефон до копирования (намеренно, по ТЗ-С)",
    "contact_email_in_field": "страница останавливает почту до копирования (намеренно)",
    "contact_url_in_field": "страница останавливает ссылку до копирования (намеренно)",
    "contact_messenger_in_field": "страница останавливает мессенджер до копирования (намеренно)",
    "contact_apt_in_field": "страница останавливает номер квартиры до копирования (намеренно)",
    "contact_dangling_in_field": "страница останавливает призыв к связи до копирования (намеренно)",
    "area_below_8": "страница требует площадь >= 8 м² (бот принимает > 0)",
    "area_above_500": "страница требует площадь <= 500 м² (бот принимает > 0)",
    "rent_below_3000": "страница требует плату >= 3000 ₽ (бот принимает любое целое)",
    "rent_above_2000000": "страница требует плату <= 2 000 000 ₽ (бот принимает любое целое)",
    "rooms_above_10": "страница ограничивает комнаты 0..10 (бот принимает любое целое)",
    "stop_in_long_answer": "страница блокирует запрещённую фразу до копирования (вместо молчаливого вырезания ботом)",
    "stop_alone": "страница даёт понятную ошибку на запрещённую фразу",
    "no_alnum_only_punct_emoji": "страница не пропускает ответ без букв и цифр (одни знаки или эмодзи)",
    "area_with_units": "страница просит только число площади без единиц («м²»)",
    "floor_with_floors_slash": "страница просит отдельный номер этажа без этажности (для этажности есть своё поле)",
    "rent_thousands_word": "страница просит полную сумму платы цифрами, чтобы точно посчитать залог",
    "deposit_percent_text": "для процентов залога на странице есть готовые кнопки «50 %» / «100 %»",
    "deposit_negative": "страница не пропускает отрицательный залог",
    "floor_negative": "страница не пропускает отрицательный этаж (бот выцепляет цифру из '-1')",
    "rooms_negative": "страница не пропускает отрицательное число комнат",
}

CONTACT_PROBES = [
    ("contact_phone_in_field", "+7 999 123-45-67", "диван, звонить +7 999 123-45-67"),
    ("contact_email_in_field", "test@example.com", "диван, почта test@example.com"),
    ("contact_url_in_field", "https://t.me/my_chat", "диван, https://t.me/my_chat"),
    ("contact_messenger_in_field", "телеграм", "диван, пишите в телеграм"),
    ("contact_apt_in_field", "кв. 12", "диван, квартира № 12"),
    ("contact_dangling_in_field", "звоните", "диван, звоните вечером"),
]


def classify_intentional_b(data: dict) -> str | None:
    """Classify per-field intentional Type-B reason without any blanket catch-all."""
    req_text = ("furniture", "appliances", "who_people", "utilities", "commission")
    all_text = req_text + ("transport", "term", "rules", "repair", "internet", "workplace", "view", "yard")
    for fld in all_text:
        val = str(data.get(fld) or "")
        low = re.sub(r"\s+", " ", val).strip().lower().replace("ё", "е")
        for phrase in bot_svc._STOPS:
            if phrase in low:
                return "stop_alone" if low == phrase else "stop_in_long_answer"
        if re.search(r"(^|[^\d])(?:\+7|8)[\s\-().]*\d(?:[\s\-().]*\d){9,10}(?!\d)", val):
            return "contact_phone_in_field"
        if re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", val):
            return "contact_email_in_field"
        if re.search(r"(?:https?://|www\.)\S+|(?:t\.me|wa\.me|vk\.com)/\S+", val, re.I):
            return "contact_url_in_field"
        if re.search(r"(^|[^а-яёa-z])(?:telegram|whatsapp|viber|телеграм[а-яё]*|вотсап[а-яё]*|ватсап[а-яё]*|вайбер[а-яё]*)(?![а-яёa-z])", val, re.I):
            return "contact_messenger_in_field"
        if re.search(r"(?:квартира\s*№\s*\d*|квартира\s+\d+|кв\.?(?!\s*м(?:етр[а-яё]*)?(?![а-яё]))\s*(?:№\s*)?\d+|кв\.(?!\s*м(?:етр[а-яё]*)?(?![а-яё]))\s*(?:№\s*)?\d*)", val, re.I):
            return "contact_apt_in_field"
        if re.search(r"(^|[^а-яёa-z])(?:тел\.?(?![а-яё])|телефон[а-яё]*|звоните|пиши(?:те)?|напишите|электронн[а-яё]*\s+почт[а-яё]*)(?![а-яё])", val, re.I):
            return "contact_dangling_in_field"
    for fld in req_text + ("city",):
        val = str(data.get(fld) or "").strip()
        if val and not re.search(r"[A-Za-zА-Яа-яЁё0-9]", val):
            return "no_alnum_only_punct_emoji"
    area = re.sub(r"[\s\u00a0\u202f]+", "", str(data.get("area") or "")).replace(",", ".")
    if re.fullmatch(r"\d+(?:\.\d+)?", area):
        af = float(area)
        if af < 8:
            return "area_below_8"
        if af > 500:
            return "area_above_500"
    rent = re.sub(r"[\s\u00a0\u202f]+", "", str(data.get("rent") or ""))
    if re.fullmatch(r"\d+", rent):
        rn = int(rent)
        if rn < 3000:
            return "rent_below_3000"
        if rn > 2000000:
            return "rent_above_2000000"
    return None


def build_cases() -> list[tuple[str, dict, str | None]]:
    """Return >= 300 deterministic cases: (label, data_dict, intentional_b_key_or_None)."""
    rng = random.Random(20261221)
    cases: list[tuple[str, dict, str | None]] = [("baseline_all", dict(BASE_DATA), None)]

    def add(label: str, patch: dict, b_key: str | None = None):
        d = dict(BASE_DATA)
        d.update(patch)
        cases.append((label, d, b_key))

    # 1. Single-field variations across all text/number/choice fields
    # city
    for i, (val, bk) in enumerate([
        ("", None), ("   ", None), ("!!!", "no_alnum_only_punct_emoji"), ("🏠", "no_alnum_only_punct_emoji"),
        ("ТОЛЬЯТТИ", None), ("Москва", None), ("г. Самара", None), ("x" * 80, None),
    ]):
        add(f"city_{i}", {"city": val}, bk)

    # area boundaries, commas, spaces, words, signs, emoji
    for i, (val, bk) in enumerate([
        ("", None), ("0", "area_below_8"), ("7", "area_below_8"), ("7.9", "area_below_8"),
        ("8", None), ("8,5", None), ("36.5", None), (" 36 ", None), ("500", None),
        ("501", "area_above_500"), ("тридцать", None), ("---", None), ("36 м²", "area_with_units"), ("🏠", None),
    ]):
        add(f"area_{i}", {"area": val}, bk)

    # floor & floors
    for i, (fl, fls, bk) in enumerate([
        ("", "9", None), ("0", "9", None), ("-1", "9", "floor_negative"), ("1", "9", None), ("9", "9", None), ("10", "9", None),
        ("1", "1", None), ("5", "", None), ("5", "0", None), ("5", "abc", None), ("пятый", "9", None),
        ("3/9", "", "floor_with_floors_slash"), ("3 из 9", "", "floor_with_floors_slash"),
        (" 5 ", " 9 ", None), ("12", "5", None),
    ]):
        add(f"floor_{i}", {"floor": fl, "floors": fls}, bk)

    # rooms: all pills + custom
    for rv in ["0", "1", "2", "3", "4", "5"]:
        add(f"rooms_pill_{rv}", {"rooms": ("pill", rv)})
    for i, (cv, bk) in enumerate([
        ("", None), ("6", None), ("10", None), ("11", "rooms_above_10"),
        ("0", None), ("-1", "rooms_negative"), ("abc", None), ("6 ", None),
    ]):
        add(f"rooms_custom_{i}", {"rooms": ("custom", cv)}, bk)

    # rent
    for i, (val, bk) in enumerate([
        ("", None), ("0", "rent_below_3000"), ("2999", "rent_below_3000"),
        ("3000", None), ("25 000", None), ("25000", None), ("25000,5", None), ("25000.5", None),
        ("2000000", None), ("2000001", "rent_above_2000000"), ("25 тыс", "rent_thousands_word"), ("договорная", None), ("---", None),
    ]):
        add(f"rent_{i}", {"rent": val}, bk)

    # deposit
    for dv in ["0", "50 %", "100 %"]:
        add(f"deposit_pill_{dv}", {"deposit": ("pill", dv)})
    for i, (cv, bk) in enumerate([
        ("", None), ("0", None), ("15000", None), ("15 000", None),
        ("-5", "deposit_negative"), ("abc", None), ("50%", "deposit_percent_text"), ("много", None),
    ]):
        add(f"deposit_custom_{i}", {"deposit": ("custom", cv)}, bk)

    # who_kids / who_pets
    for kv in ["да", "нет", "обсуждается"]:
        add(f"kids_{kv}", {"who_kids": ("pill", kv)})
        add(f"pets_{kv}", {"who_pets": ("pill", kv)})

    # text fields: furniture, appliances, who_people, utilities, commission, plus optional text fields
    text_samples = [
        ("empty", ""),
        ("spaces", "   "),
        ("punct", "...,,,---"),
        ("emoji_only", "🛋️📺"),
        ("emoji_plus", "диван 🛋️, шкаф"),
        ("caps", "ДИВАН, КРОВАТЬ, ШКАФ"),
        ("kvm_valid", "шкаф 2 кв. м, стол"),
        ("kvm_dot", "кухня 10 кв.м."),
        ("kvm_10_space", "10 кв. м"),
        ("kvm_10_dot", "10 кв.м"),
        ("kvm_10_meters", "10 кв. метров"),
        ("kvm_10_no_dot", "10 кв м"),
        ("kvm_balcony", "балкон 3 кв. метра"),
        ("kv_bare", "кв."),
        ("kv_12_space", "кв 12"),
        ("kv_12_nospace", "кв12"),
        ("kv_full_12", "квартира 12"),
        ("kv_full_no12", "квартира №12"),
        ("kv_dot_12", "кв. 12"),
        ("long_280", "диван, кровать, шкаф, " * 12),
    ]
    req_text = {"furniture", "appliances", "who_people", "utilities", "commission"}
    apt_tags = {"kv_bare", "kv_12_space", "kv_12_nospace", "kv_full_12", "kv_full_no12", "kv_dot_12"}
    for fld in ["furniture", "appliances", "who_people", "utilities", "commission", "transport", "term", "rules", "repair", "internet", "workplace", "view", "yard"]:
        for tag, val in text_samples:
            bk = None
            if tag in apt_tags:
                bk = "contact_apt_in_field"
            elif tag in ("punct", "emoji_only") and fld in req_text:
                bk = "no_alnum_only_punct_emoji"
            add(f"{fld}_{tag}", {fld: val}, bk)

    # Extra probes from return-1
    add("stop_double_space", {"commission": "без  посредников"}, "stop_alone")
    add("stop_nbsp", {"commission": "без\u00a0посредников"}, "stop_alone")
    add("dangling_po_telefonu", {"rules": "вопросы по телефону"}, "contact_dangling_in_field")
    add("apt_mira_kv_12", {"transport": "ул. Мира 5, кв 12"}, "contact_apt_in_field")
    add("apt_mira_kvartira_12", {"transport": "ул. Мира 5, квартира 12"}, "contact_apt_in_field")

    # _STOPS from bot (never hardcoded)
    for idx, phrase in enumerate(bot_svc._STOPS):
        for fld in ["commission", "furniture", "rules", "utilities", "who_people"]:
            add(f"stop_{idx}_{fld}_alone", {fld: phrase}, "stop_alone")
            add(f"stop_{idx}_{fld}_upper", {fld: phrase.upper()}, "stop_alone")
            add(f"stop_{idx}_{fld}_inside", {fld: f"обычный ответ, {phrase}, подробнее"}, "stop_in_long_answer")

    # Contacts from bot
    for ckey, alone, inside in CONTACT_PROBES:
        for fld in ["furniture", "commission", "utilities", "transport", "rules"]:
            add(f"{ckey}_{fld}_alone", {fld: alone}, ckey)
            add(f"{ckey}_{fld}_inside", {fld: inside}, ckey)

    # 50+ random combinations
    pool_text = [
        "диван, шкаф", "нет", "   ", "!!!", "🛋️", "25 000", "без посредников",
        "только славянам", "шкаф 2 кв. м", "кв.", "тел. 89991112233", "хороший вариант",
    ]
    pool_num = ["0", "5", "8", "36", "36,5", "25 000", "25000", "abc", "", "999"]
    for i in range(60):
        patch = {
            "city": rng.choice(["Тольятти", "Самара", "   ", "🏠"]),
            "area": rng.choice(pool_num),
            "floor": rng.choice(["1", "5", "12", "0", "abc", ""]),
            "floors": rng.choice(["", "5", "9", "abc"]),
            "furniture": rng.choice(pool_text),
            "appliances": rng.choice(pool_text),
            "who_people": rng.choice(pool_text),
            "rent": rng.choice(["3000", "25000", "25 000", "500", "abc", ""]),
            "utilities": rng.choice(pool_text),
            "commission": rng.choice(pool_text),
            "rules": rng.choice(["", "курение нельзя", "только славяне", "🏠"]),
        }
        # Classify expected intentional B if any triggered
        b_key = None
        for ckey, _, _ in CONTACT_PROBES:
            # skip complex auto-guess on random: we check bot vs page directly in audit,
            # and in gate mode we only put clean random combos or classify known intentional B
            pass
        # Keep random combos free of intentional-B contacts/stops/bounds unless tagged
        add(f"rand_{i}", patch, classify_intentional_b(patch))

    return cases


def build_bot_text_from_data(captions: list[str], data: dict) -> str:
    """Reconstruct exact page output format for Type-B checks when page blocked copying."""
    lines = ['Анкета «Объявление о сдаче квартиры» · форма v1']
    keys = list(bot_svc.ANKETA_TEXT_CAPTIONS.keys())
    field_order = [bot_svc.ANKETA_TEXT_CAPTIONS[k] for k in keys]
    for cap, key in zip(keys, field_order):
        val = data.get(key, "")
        if isinstance(val, tuple):
            mode, v = val
            out = v if mode == "pill" else v
        else:
            out = val
        out = re.sub(r"\s+", " ", str(out)).strip()
        if out:
            lines.append(f"{cap}: {out}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit", action="store_true", help="Print all Type A and Type B discrepancies without failing")
    ap.add_argument("--shots", type=Path, default=None)
    ap.add_argument("--html-file", type=Path, default=ROOT / "rieltor" / "obyavlenie-anketa.html")
    ap.add_argument(
        "--kit-dir",
        type=Path,
        default=Path("C:/Users/user/.claude/0 ProEKTi/client-agent-kit-nomer"),
        help="Path to client-agent-kit checkout containing ad85933d _APT",
    )
    args = ap.parse_args(argv)

    kit_apt_sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=str(args.kit_dir)).decode("utf-8").strip()
    print(f"KIT_APT dir={args.kit_dir} sha={kit_apt_sha}")

    html_text = args.html_file.read_bytes().decode("utf-8")
    cases = build_cases()
    assert len(cases) >= 300, f"expected >= 300 cases, got {len(cases)}"

    type_a: list[tuple[str, list[str]]] = []
    type_b: list[tuple[str, str | None, list[str]]] = []
    js_errors: list[str] = []
    foreign_reqs: list[str] = []
    results: list[tuple[str, bool, str]] = []

    def record(name: str, ok: bool, detail: str = ""):
        results.append((name, ok, detail))
        mark = "ok  " if ok else "FAIL"
        print(f"  {mark} {name}" + (f": {detail}" if detail and not ok else ""))

    with Served(None, ROOT) as srv, sync_playwright() as pw:
        base = srv.base
        br = pw.chromium.launch()
        try:
            ctx = br.new_context(viewport={"width": 1440, "height": 900}, locale="ru-RU")
            host = urlparse(base).netloc

            def handle_route(route):
                url = route.request.url
                parsed = urlparse(url)
                if parsed.netloc not in (host, "127.0.0.1", "localhost") and not parsed.netloc.startswith("127.0.0.1:") and not parsed.netloc.startswith("localhost:"):
                    foreign_reqs.append(url)
                    route.abort()
                    return
                if parsed.path == PAGE:
                    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html_text)
                    return
                route.continue_()

            ctx.route("**/*", handle_route)
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: js_errors.append(str(e)[:120]))
            pg.on("console", lambda m: js_errors.append("console:" + m.text[:120]) if m.type == "error" else None)

            pg.goto(base + PAGE, wait_until="domcontentloaded")
            settle(pg)

            # C5: captions on page == ANKETA_TEXT_CAPTIONS
            page_labels = pg.evaluate("""() => {
              const out = [];
              document.querySelectorAll('.field').forEach(c => {
                const k = c.getAttribute('data-key');
                const l = c.querySelector('.flabel');
                if (k && l) out.push([k, l.textContent.replace(/\\?+$/, '').trim()]);
              });
              return out;
            }""")
            bot_pairs = [(v, k) for k, v in bot_svc.ANKETA_TEXT_CAPTIONS.items()]
            c5_ok = len(page_labels) == len(bot_pairs) and dict(page_labels) == dict(bot_pairs)
            record("C5_captions_match_bot", c5_ok, f"page={page_labels!r} bot={bot_pairs!r}")

            # C3: baseline text byte-for-byte vs 7679a3c
            base_7679 = subprocess.check_output(
                ["git", "show", "7679a3c:rieltor/obyavlenie-anketa.html"],
                cwd=str(ROOT),
            ).decode("utf-8")

            def run_one(data: dict) -> tuple[bool, str, list[dict]]:
                return pg.evaluate("""(data) => {
                  const clearBtn = document.getElementById('clearBtn');
                  if (clearBtn) clearBtn.click();
                  for (const [k, v] of Object.entries(data)) {
                    if (Array.isArray(v)) {
                      const [mode, val] = v;
                      const grp = document.getElementById('g-' + k);
                      if (grp) {
                        const btn = grp.querySelector('.pill[data-val="' + mode + '"]') || grp.querySelector('.pill[data-val="' + val + '"]');
                        if (btn) btn.click();
                      }
                      if (mode === 'custom') {
                        const inp = document.getElementById('in-' + k);
                        if (inp) {
                          inp.value = val;
                          inp.dispatchEvent(new Event('input', { bubbles: true }));
                        }
                      }
                    } else {
                      const inp = document.getElementById('in-' + k);
                      if (inp) {
                        inp.value = v;
                        inp.dispatchEvent(new Event('input', { bubbles: true }));
                      }
                    }
                  }
                  document.getElementById('copyBtn').click();
                  const errHidden = document.getElementById('errPanel').hidden;
                  const outText = errHidden ? document.getElementById('outBox').value : '';
                  const fieldErrs = [];
                  document.querySelectorAll('.field.err').forEach(f => {
                    const e = f.querySelector('.ferr');
                    fieldErrs.push({ key: f.getAttribute('data-key'), msg: e ? e.textContent : '' });
                  });
                  return [errHidden, outText, fieldErrs];
                }""", data)

            # Run baseline first
            ok_base, out_base, _ = run_one(BASE_DATA)
            bot_base = bot_svc.precheck_text(out_base) if ok_base else ["PAGE_BLOCKED"]
            # Also get 7679a3c baseline text
            ctx2 = br.new_context(viewport={"width": 1440, "height": 900}, locale="ru-RU")
            ctx2.route("**/*", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8", body=base_7679) if urlparse(r.request.url).path == PAGE else r.continue_())
            pg2 = ctx2.new_page()
            pg2.goto(base + PAGE, wait_until="domcontentloaded")
            settle(pg2)
            out_7679 = pg2.evaluate("""(data) => {
              for (const [k, v] of Object.entries(data)) {
                if (Array.isArray(v)) {
                  const [mode, val] = v;
                  const grp = document.getElementById('g-' + k);
                  const btn = grp && (grp.querySelector('.pill[data-val="' + mode + '"]') || grp.querySelector('.pill[data-val="' + val + '"]'));
                  if (btn) btn.click();
                } else {
                  const inp = document.getElementById('in-' + k);
                  if (inp) { inp.value = v; inp.dispatchEvent(new Event('input', { bubbles: true })); }
                }
              }
              document.getElementById('copyBtn').click();
              return document.getElementById('outBox').value;
            }""", BASE_DATA)
            ctx2.close()
            record("C3_baseline_exact", ok_base and bot_base == [] and out_base == out_7679, f"bot={bot_base!r}")

            # Run all >= 300 cases on the single open page
            missed_b: list[tuple[str, str]] = []
            for label, data, b_key in cases:
                page_ok, out_text, field_errs = run_one(data)
                if page_ok:
                    if b_key:
                        missed_b.append((label, b_key))
                    bot_errs = bot_svc.precheck_text(out_text)
                    if bot_errs:
                        type_a.append((label, bot_errs))
                else:
                    sim_text = build_bot_text_from_data([], data)
                    bot_errs = bot_svc.precheck_text(sim_text)
                    if not bot_errs:
                        type_b.append((label, b_key, [f["msg"] for f in field_errs]))

            if args.audit:
                print(f"\nAUDIT SUMMARY: total={len(cases)} type_A={len(type_a)} type_B={len(type_b)}")
                print("--- TYPE A (page passed, bot rejected) ---")
                for lbl, berrs in type_a[:60]:
                    print(f"  A: {lbl} -> {berrs}")
                if len(type_a) > 60:
                    print(f"  ... and {len(type_a) - 60} more Type A")
                print("--- TYPE B (page rejected, bot accepted) ---")
                for lbl, bk, perrs in type_b[:60]:
                    print(f"  B ({bk}): {lbl} -> {perrs}")
                if len(type_b) > 60:
                    print(f"  ... and {len(type_b) - 60} more Type B")
                return 0

            record("C1_zero_type_A", len(type_a) == 0, f"count={len(type_a)} sample={type_a[:5]!r}")
            unexpected_b = [(l, bk, pe) for l, bk, pe in type_b if bk not in INTENTIONAL_B_REASONS]
            record("C2_only_intentional_type_B", len(unexpected_b) == 0 and len(missed_b) == 0, f"unexpected={unexpected_b[:5]!r} missed={missed_b[:5]!r}")

            # C4: every _STOPS phrase and every contact kind gives error at the right field
            c4_bad = []
            for idx, phrase in enumerate(bot_svc._STOPS):
                ok_s, _, ferrs = run_one({**BASE_DATA, "commission": phrase})
                if ok_s or not any(f["key"] == "commission" and f["msg"] for f in ferrs):
                    c4_bad.append(("stop", phrase, ok_s, ferrs))
            for ckey, alone, _ in CONTACT_PROBES:
                ok_c, _, ferrs = run_one({**BASE_DATA, "furniture": alone})
                if ok_c or not any(f["key"] == "furniture" and f["msg"] for f in ferrs):
                    c4_bad.append(("contact", ckey, ok_c, ferrs))
            record("C4_stops_and_contacts_at_field", not c4_bad, f"bad={c4_bad[:3]!r}")

            # C6: 390px viewport error text doesn't overflow + 0 JS errors / foreign requests
            ctx390 = br.new_context(viewport={"width": 390, "height": 844}, locale="ru-RU")
            ctx390.route("**/*", handle_route)
            pg390 = ctx390.new_page()
            pg390.on("pageerror", lambda e: js_errors.append(str(e)[:120]))
            pg390.goto(base + PAGE, wait_until="domcontentloaded")
            settle(pg390)
            pg390.evaluate("""(data) => {
              for (const [k, v] of Object.entries(data)) {
                if (Array.isArray(v)) {
                  const [mode, val] = v;
                  const grp = document.getElementById('g-' + k);
                  const btn = grp && (grp.querySelector('.pill[data-val="' + mode + '"]') || grp.querySelector('.pill[data-val="' + val + '"]'));
                  if (btn) btn.click();
                } else {
                  const inp = document.getElementById('in-' + k);
                  if (inp) { inp.value = v; inp.dispatchEvent(new Event('input', { bubbles: true })); }
                }
              }
              document.getElementById('copyBtn').click();
            }""", {**BASE_DATA, "commission": "без посредников"})
            overflow = pg390.evaluate("""() => {
              const bad = [];
              const vw = document.documentElement.clientWidth;
              document.querySelectorAll('.ferr:not([hidden]), #errPanel:not([hidden]) li').forEach(el => {
                const r = el.getBoundingClientRect();
                if (r.right > vw + 1 || el.scrollWidth > el.clientWidth + 2) bad.push(el.textContent.slice(0, 40));
              });
              return bad;
            }""")
            if args.shots:
                args.shots.mkdir(parents=True, exist_ok=True)
                pg390.locator("#f-commission").scroll_into_view_if_needed()
                pg390.screenshot(path=str(args.shots / "anketa_390_bez_posrednikov.png"))
            ctx390.close()
            record("C6_no_js_foreign_and_390_no_overflow", not js_errors and not foreign_reqs and not overflow, f"js={js_errors} foreign={foreign_reqs} overflow={overflow}")

            # C7: every contact/apt case blocked on 7679a3c is also blocked on the updated page
            c7_probes = [
                ("apt_kv_12", {**BASE_DATA, "transport": "ул. Мира 5, кв 12"}),
                ("apt_kv12", {**BASE_DATA, "transport": "кв12"}),
                ("apt_kvartira_12", {**BASE_DATA, "transport": "ул. Мира 5, квартира 12"}),
                ("apt_kvartira_no12", {**BASE_DATA, "transport": "квартира №12"}),
                ("apt_kv_dot_12", {**BASE_DATA, "transport": "ул. Мира 5, кв. 12"}),
                ("phone", {**BASE_DATA, "furniture": "диван, +7 999 123-45-67"}),
                ("email", {**BASE_DATA, "furniture": "test@example.com"}),
                ("url", {**BASE_DATA, "furniture": "https://t.me/chat"}),
                ("messenger", {**BASE_DATA, "furniture": "пишите в телеграм"}),
                ("dangling_tel", {**BASE_DATA, "rules": "вопросы по телефону"}),
                ("dangling_call", {**BASE_DATA, "rules": "звоните вечером"}),
                ("area_kvartira_36_m2", {**BASE_DATA, "repair": "квартира 36 м²"}),
                ("area_kvartira_36_5_m2", {**BASE_DATA, "repair": "квартира 36,5 м²"}),
                ("area_kv_36_m2", {**BASE_DATA, "repair": "кв. 36 м²"}),
            ]
            area_not_apt_allowed = {"area_kvartira_36_m2", "area_kvartira_36_5_m2", "area_kv_36_m2"}
            ctx_old = br.new_context(viewport={"width": 1440, "height": 900}, locale="ru-RU")
            ctx_old.route("**/*", lambda r: r.fulfill(status=200, content_type="text/html; charset=utf-8", body=base_7679) if urlparse(r.request.url).path == PAGE else r.continue_())
            pg_old = ctx_old.new_page()
            pg_old.goto(base + PAGE, wait_until="domcontentloaded")
            settle(pg_old)
            c7_regressions = []
            c7_area_exceptions = []
            for pname, pdata in c7_probes:
                old_ok = pg_old.evaluate("""(data) => {
                  const clearBtn = document.getElementById('clearBtn');
                  if (clearBtn) clearBtn.click();
                  for (const [k, v] of Object.entries(data)) {
                    if (Array.isArray(v)) {
                      const [mode, val] = v;
                      const grp = document.getElementById('g-' + k);
                      const btn = grp && (grp.querySelector('.pill[data-val="' + mode + '"]') || grp.querySelector('.pill[data-val="' + val + '"]'));
                      if (btn) btn.click();
                    } else {
                      const inp = document.getElementById('in-' + k);
                      if (inp) { inp.value = v; inp.dispatchEvent(new Event('input', { bubbles: true })); }
                    }
                  }
                  document.getElementById('copyBtn').click();
                  return document.getElementById('errPanel').hidden;
                }""", pdata)
                new_ok, _, _ = run_one(pdata)
                if not old_ok and new_ok:
                    if pname in area_not_apt_allowed:
                        c7_area_exceptions.append((pname, "area_not_apt"))
                    else:
                        c7_regressions.append(pname)
            ctx_old.close()
            if c7_area_exceptions:
                print(f"  info C7_exceptions={c7_area_exceptions!r}")
            record("C7_no_regression_vs_7679a3c", not c7_regressions, f"regressions={c7_regressions!r}")

            # C8: deposit button sums for rent="25 000" equal rent="25000"
            def deposit_labels(rent_val: str) -> list[str]:
                run_one({**BASE_DATA, "rent": rent_val})
                return pg.evaluate("""() => [
                  document.querySelector('#g-deposit .pill[data-val="50 %"]')?.textContent || '',
                  document.querySelector('#g-deposit .pill[data-val="100 %"]')?.textContent || '',
                  document.getElementById('depNote')?.textContent || '',
                ]""")

            d_plain = deposit_labels("25000")
            d_spaced = deposit_labels("25 000")
            record("C8_deposit_sums_with_spaced_rent", d_plain == d_spaced and "12 500" in d_spaced[0] and "25 000" in d_spaced[1], f"plain={d_plain!r} spaced={d_spaced!r}")

            # C9: page apt detection matches bot _APT from kit-dir (test_1, test_2, test_10) + no lookbehind
            import importlib.util

            def _load_mod(mod_name: str, mod_path: Path):
                spec = importlib.util.spec_from_file_location(mod_name, str(mod_path))
                mod = importlib.util.module_from_spec(spec)
                assert spec and spec.loader
                spec.loader.exec_module(mod)
                return mod

            kit_op = args.kit_dir / "operator"
            if str(kit_op) not in sys.path:
                sys.path.insert(0, str(kit_op))
            kit_oa_ns = {
                "__name__": "uslugi.services._kit_apt_check",
                "__package__": "uslugi.services",
                "__file__": str(args.kit_dir / "operator" / "uslugi" / "services" / "obyavlenie_arenda.py"),
            }
            exec(
                compile(
                    (args.kit_dir / "operator" / "uslugi" / "services" / "obyavlenie_arenda.py").read_text(encoding="utf-8"),
                    "kit_obyavlenie_arenda.py",
                    "exec",
                ),
                kit_oa_ns,
            )
            kit_apt = kit_oa_ns["_APT"]
            kit_tests_dir = args.kit_dir / "tests"
            if str(kit_tests_dir) not in sys.path:
                sys.path.insert(0, str(kit_tests_dir))
            t_nk = _load_mod("_kit_test_nomer_kv", kit_tests_dir / "test_obyavlenie_nomer_kvartiry.py")

            starts = ["", "д.5 ", "ул. Мира 5 ", "ул. Мира 5, "]
            records = ["кв.12", "кв. 12", "квартира № 12"]
            tails = ["", ", 3 подъезд", " 3 подъезд", " подъезд 3", " спросить Анну", " с ремонтом", " (2 этаж)", "\nдомофон"]
            c9_strings = (
                [apt for apt, _num in t_nk.APT_CASES]
                + list(t_nk.SAFE_CASES)
                + [f"{st}{rec}{tl}" for st in starts for rec in records for tl in tails]
            )
            page_hits = pg.evaluate(
                """(strings) => strings.map(s => {
                  const inp = document.getElementById('in-furniture');
                  inp.value = s;
                  inp.dispatchEvent(new Event('input', { bubbles: true }));
                  document.getElementById('copyBtn').click();
                  const errs = Array.from(document.querySelectorAll('#errList li')).map(li => li.textContent || '');
                  return errs.some(e => e.includes('похоже на номер квартиры'));
                })""",
                c9_strings,
            )
            # Restore valid form and take 390px screenshot of new apt error if --shots given
            c9_mismatches = []
            for s, pg_hit in zip(c9_strings, page_hits):
                bot_hit = kit_apt.search(s) is not None
                if pg_hit != bot_hit:
                    c9_mismatches.append((s, pg_hit, bot_hit))
            has_lookbehind = "(?<" in html_text
            if args.shots:
                args.shots.mkdir(parents=True, exist_ok=True)
                pg.set_viewport_size({"width": 390, "height": 844})
                run_one({**BASE_DATA, "transport": "ул. Мира 5, кв. 12, 3 подъезд"})
                pg.locator("#errPanel").scroll_into_view_if_needed()
                pg.screenshot(path=str(args.shots / "390_apt_error.png"), full_page=False)
            record(
                "C9_apt_parity_with_bot",
                not c9_mismatches and not has_lookbehind,
                f"mismatches={c9_mismatches[:5]!r} lookbehind={has_lookbehind}",
            )
        finally:
            br.close()

    ok = all(r[1] for r in results)
    print(f"ANKETA-PARITY status={'ok' if ok else 'fail'} checks={len(results)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
