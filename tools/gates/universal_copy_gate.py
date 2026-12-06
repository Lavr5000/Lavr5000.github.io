#!/usr/bin/env python
"""G-F1: the voice of the site (plan aivibes-universal-agents-2026-12-06, stream F).

The site speaks as a company (the seller is IE Lavrova): no person, no profession and years, no geography, no names
of model providers, no first person singular. «Лаврова/Лавровой/Лаврову» (the seller) is allowed.

    python tools/gates/universal_copy_gate.py            # the site: sitemap pages + /spasibo/ + llms.txt + the texts of the site scripts
    python tools/gates/universal_copy_gate.py --kit DIR… # the texts of the kit (G6): only the voice and the personal, NO list of models
    python tools/gates/universal_copy_gate.py --selftest # the regular expressions against fixed samples

The page text is the rendered DOM (Playwright, local server): textContent of <body> without script/style (so a collapsed
<details> and a closed <dialog> are read too), alt/title/aria-label, <title>, every <meta content>, JSON-LD.

Exempt (by selector or page), every exemption is printed with the number of hits it hides:
  [data-requisites]                              the seller's block in the footer
  /oferta.html /privacy.html /soglasie-dostup.html  legal texts
  /blog/*                                        decision R-8 of the owner is pending: the blog keeps its author's voice;
                                                 the article «Два клиента, три модели» (blog/dva-klienta-tri-modeli/) is not touched
Reported, not failing (outside stream F; the findings go to the owner): /apps/transkribator/.
First person singular is checked only in the marketing blocks (`main section`) of the pages in VOICE_PAGES and in the
strings of the site scripts; the consent texts in the dialogs speak as the client («Я принимаю») and are not checked.
Last line: G-F1 status=ok|fail ...   Exit 0 only for status=ok.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _site import ROOT, Served, block_metrika, file_of, sitemap_paths  # noqa: E402

# ---- the lists --------------------------------------------------------------------------------------------------
PERSONAL = (r"\bинженер|строител|\b14 лет|Тольятти|приезжа|\bДенис\w*|\bД\.\s*(?:[А-Я]\.\s*)?Лавров\w*|\bЛавров(?:ым|е)?\b")
MODELS = (r"GLM|Z\.?ai|DeepSeek|Claude|Anthropic|Gemini|OpenAI|ChatGPT|GPT|Codex|Qwen|Grok|Kimi|Sonnet|Opus|мировые модели")
TERMS_SITE = re.compile(PERSONAL + "|" + MODELS, re.I)
TERMS_KIT = re.compile(r"\bинженер|\b14 лет|Тольятти|приезжа|\bДенис\w*|\bД\.\s*(?:[А-Я]\.\s*)?Лавров\w*|\bЛавров(?:ым|е)?\b", re.I)
# the claims that wait for the live test T2, and the retired promise
# PO 06.12 (variant B of site-copy-v1): the MAX tile and card may say this; the VPN gate keeps «VPN» inside [data-product=setup-max-agent]
MAX_CLAIM_OK = re.compile(r"Без VPN(?:,|:) работает и при блокировках(?:, и в белых списках)?")
CLAIMS = re.compile(r"при блокировк|белых списк|белые списки|скоро появит|скоро запуск", re.I)

# phrases of the site that carry a word of the lists and are not about a person: the name of the separate section
ALLOWED = [r"Для строителей", r"Сервисы для строителей", r"сервисы для строительных документов"]
ALLOWED_RE = re.compile("|".join(ALLOWED), re.I)
# quoted names of the bot's buttons are the client's own words, not the seller's voice
ALLOWED_VOICE = re.compile(r"«Я оплатил на сайте»")

# first person singular: pronouns and the frequent verbs of the site (1st person, singular), 90+ forms
PRONOUNS = ["я", "мне", "меня", "мной", "мною", "мой", "моя", "моё", "мои", "моих", "моим", "моего", "моей", "мою"]
VERBS = """настраиваю настрою донастраиваю подстрою помогу помогаю ставлю поставлю установлю устанавливаю показываю покажу
приезжаю приеду отвечу отвечаю пришлю присылаю свяжусь связываюсь остаюсь останусь разбираю разберу обновляю обновлю
считаю посчитаю делаю сделаю вижу смотрю посмотрю поправляю поправлю проверяю проверю готовлю подготовлю подключаю подключу
оформляю оформлю назову называю напишу пишу расскажу рассказываю соберу собираю уточню уточняю объясню объясняю договорюсь
договариваюсь работаю довожу доведу веду создаю создам читаю ищу найду беру возьму предлагаю предложу рекомендую советую
обещаю гарантирую отправляю отправлю принимаю приму выбираю запускаю запущу учу научу вожу продаю продам беспокою
консультирую открываю открою закрываю закрою создаю сопровождаю сопровожу обслуживаю веду занимаюсь займусь решаю решу пользуюсь""".split()
VOICE_RE = re.compile(r"(?<![А-Яа-яЁё])(?:" + "|".join(sorted(set(PRONOUNS + VERBS), key=len, reverse=True)) + r")(?![А-Яа-яЁё])", re.I)

VOICE_PAGES = ["/", "/spasibo/"]
EXEMPT_LEGAL = {"/oferta.html", "/privacy.html", "/soglasie-dostup.html"}
EXEMPT_R8 = "/blog/"
REPORT_ONLY = {"/apps/transkribator/": "authored page of the free app («Я строитель…»): outside stream F, the owner decides"}
SCRIPTS = ["assets/agent-demo.js", "assets/pay.js", "assets/spasibo.js", "services.config.js"]
EXTRA_PAGES = ["/spasibo/"]

EXTRACT = r"""() => {
  const out = {title: document.title, attrs: [], metas: [], ld: [], body: '', main: '', vpn: []};
  const clean = (root, extra) => {
    const c = root.cloneNode(true);
    c.querySelectorAll('script,style,noscript,template,[data-requisites]' + (extra || '')).forEach(n => n.remove());
    return c.textContent.replace(/\s+/g, ' ').trim();
  };
  out.body = clean(document.body);
  out.main = Array.from(document.querySelectorAll('main section')).map(s => clean(s, ',dialog')).join(' \n ');
  for (const el of document.querySelectorAll('[alt],[title],[aria-label]')) {
    if (el.closest('[data-requisites]')) continue;
    for (const a of ['alt', 'title', 'aria-label']) { const v = el.getAttribute(a); if (v) out.attrs.push(v); }
  }
  for (const m of document.querySelectorAll('meta[content]')) {
    const k = m.getAttribute('name') || m.getAttribute('property') || '';
    if (/^(description|og:|twitter:|keywords)/i.test(k)) out.metas.push(k + '=' + m.getAttribute('content'));
  }
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) out.ld.push(s.textContent);
  // the phrase about VPN may stand only inside the card or tile of the MAX agent
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) {
    if (/VPN|ВПН/i.test(n.nodeValue) && !n.parentElement.closest('script,style,[data-requisites]'))
      out.vpn.push({text: n.nodeValue.trim().slice(0, 120), ok: !!n.parentElement.closest('[data-product="setup-max-agent"]')});
  }
  return out;
}"""


def ctx(text: str, m: re.Match, n: int = 40) -> str:
    return re.sub(r"\s+", " ", text[max(0, m.start() - n): m.end() + n])


def scan(text: str, terms: re.Pattern) -> list[tuple[str, str]]:
    text = ALLOWED_RE.sub(" ", text)
    return [(m.group(0), ctx(text, m)) for m in terms.finditer(text)]


def voice_hits(text: str) -> list[tuple[str, str]]:
    text = ALLOWED_VOICE.sub(" ", text)
    return [(m.group(0), ctx(text, m)) for m in VOICE_RE.finditer(text)]


def js_strings(src: str) -> str:
    """The Cyrillic string literals of a script (what a visitor can read)."""
    lits = re.findall(r"'((?:[^'\\\n]|\\.)*[А-Яа-яЁё](?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*[А-Яа-яЁё](?:[^\"\\\n]|\\.)*)\"", src)
    return " \n ".join(a or b for a, b in lits)


def selftest() -> int:
    must_hit = ["Инженер-строитель, 14 лет в стройке", "в Тольятти приезжаю", "Денис Лавров", "Д. Лавров", "Лавров", "Лавровым",
                "модель GLM", "Z.ai", "DeepSeek", "лучшие мировые модели", "Claude Code", "Я настраиваю помощника", "помогу вам",
                "приезжаю к клиенту"]
    must_pass = ["ИП Лаврова Ю.Н.", "Услугу оказывает ИП Лаврова Юлия Николаевна", "Лавровой", "Лаврову", "мы настраиваем помощника",
                 "Для строителей", "Сервисы для строителей", "ваш компьютер"]
    bad = []
    for t in must_hit:
        if not (scan(t, TERMS_SITE) or VOICE_RE.search(t)):
            bad.append(f"should be found: {t!r}")
    for t in must_pass:
        if scan(t, TERMS_SITE) or VOICE_RE.search(t):
            bad.append(f"should pass: {t!r}")
    if scan("Claude и GLM", TERMS_KIT):
        bad.append("kit mode must not look for models")
    if not scan("Денис", TERMS_KIT):
        bad.append("kit mode must look for the personal")
    print(f"voice forms: {len(set(PRONOUNS + VERBS))} (pronouns {len(PRONOUNS)}, verbs {len(set(VERBS))})")
    if len(set(VERBS)) < 60:
        bad.append("the verb list has less than 60 forms")
    for b in bad:
        print("SELFTEST FAIL", b)
    print(f"G-F1 selftest status={'ok' if not bad else 'fail'} fails={len(bad)}")
    return 0 if not bad else 1


def run_kit(dirs: list[str]) -> int:
    files = []
    for d in dirs:
        p = Path(d)
        files += [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in (".md", ".txt", ".yaml", ".yml", ".json", ".j2", ".html")]
    findings = []
    for f in sorted(files):
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for hit, c in scan(text, TERMS_KIT):
            findings.append((str(f), "personal", hit, c))
        # the voice of a template: only the first person singular verbs, not the pronoun «я» (it also stands in code and quotes)
        for m in VOICE_RE.finditer(text):
            w = m.group(0).lower()
            if w in PRONOUNS:
                continue
            findings.append((str(f), "voice", m.group(0), ctx(text, m)))
    for f, kind, hit, c in findings[:60]:
        print(f"FAIL {f}: {kind}: {hit!r} ... {c}")
    print(f"G-F1 status={'ok' if not findings else 'fail'} mode=kit files={len(files)} findings={len(findings)} models_checked=0")
    return 0 if not findings else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", nargs="+", metavar="DIR")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if args.kit:
        return run_kit(args.kit)

    from playwright.sync_api import sync_playwright

    root = Path(args.root)
    paths = list(dict.fromkeys(sitemap_paths(root) + EXTRA_PAGES))
    fails, hidden, reported = [], {}, {}
    n_pages = 0
    with Served(root) as base, sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 900})
        block_metrika(pg)
        for path in paths:
            pg.goto(base + path, wait_until="load")
            d = pg.evaluate(EXTRACT)
            n_pages += 1
            blob = " \n ".join([d["title"], d["body"], *d["attrs"], *d["metas"], *d["ld"]])
            hits = scan(blob, TERMS_SITE) + [(m.group(0), ctx(blob, m)) for m in CLAIMS.finditer(MAX_CLAIM_OK.sub(" ", blob))]
            if path in EXEMPT_LEGAL or path.startswith(EXEMPT_R8):
                hidden[path] = len(hits)
                continue
            if path in REPORT_ONLY:
                reported[path] = hits
                continue
            for h, c in hits:
                fails.append((path, "term", h, c))
            for v in d["vpn"]:
                if not v["ok"]:
                    fails.append((path, "vpn-outside-max-card", "VPN", v["text"]))
            if path in VOICE_PAGES:
                for h, c in voice_hits(d["main"]):
                    fails.append((path, "first-person", h, c))
        br.close()

    # llms.txt: the lines of the exempt pages are left out (their descriptions are the blog's own text)
    llms = (root / "llms.txt").read_text(encoding="utf-8")
    kept = [ln for ln in llms.splitlines() if not re.search(r"ai-vibes\.ru/(blog/|apps/|oferta\.html|privacy\.html|soglasie-dostup\.html)", ln)]
    skipped = len(llms.splitlines()) - len(kept)
    for h, c in scan("\n".join(kept), TERMS_SITE) + [(m.group(0), ctx("\n".join(kept), m)) for m in CLAIMS.finditer("\n".join(kept))]:
        fails.append(("llms.txt", "term", h, c))
    # the texts of the site scripts
    for rel in SCRIPTS:
        f = root / rel
        if not f.exists():
            continue
        strings = js_strings(f.read_text(encoding="utf-8"))
        for h, c in scan(strings, TERMS_SITE):
            fails.append((rel, "term", h, c))
        for h, c in voice_hits(strings):
            fails.append((rel, "first-person", h, c))
    # the soglasie page exists as a draft: its own exemption is listed, the page is not scanned
    for f, kind, hit, c in fails[:80]:
        print(f"FAIL {f}: {kind}: {hit!r} ... {c}")
    for p, n in sorted(hidden.items()):
        print(f"exempt {p}: {n} hit(s) hidden ({'legal text' if p in EXEMPT_LEGAL else 'R-8 pending'})")
    for p, hits in reported.items():
        print(f"report {p}: {len(hits)} hit(s) NOT failing: {REPORT_ONLY[p]}" + "".join(f"\n       {h!r} ... {c}" for h, c in hits[:3]))
    print(f"exempt blog: article dva-klienta-tri-modeli not touched (decision R-8 pending); llms.txt lines left out (blog, apps, legal): {skipped}")
    print(f"G-F1 status={'ok' if not fails else 'fail'} pages={n_pages} findings={len(fails)} exempt_pages={len(hidden)} report_only={sum(len(h) for h in reported.values())}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
