#!/usr/bin/env python
"""Gate of the «Риэлтор» tab (/rieltor/): catalog tiles, subscription tile, menu item. Plan: razovye-uslugi PLAN.md section 5, E6.

    python tests/rieltor_tab_check.py [base_url]          # without base_url a local http.server is started on a free port
    python tests/rieltor_tab_check.py --list               # case ids and their sha256 (the frozen list)

Playwright, Chromium. Nothing leaves the machine: every request to a foreign host is aborted and counted, the order API
(api.ai-vibes.ru) is intercepted and must never be called. Nothing is paid, nothing is sent.

What is checked (ids are printed as `  ok   <id>` / `  FAIL <id>: <reason>`):
  * the catalog copy `uslugi.catalog.js`: its sha256 is the canonical one, it equals the kit catalog (if the kit is found:
    USLUGI_KIT_ROOT or the default working copy) - otherwise that case is SKIP, not counted;
  * the static fallback list between `<!-- USLUGI:BEGIN -->` and `<!-- USLUGI:END -->` (what a visitor without scripts sees)
    equals the catalog: ids, order, prices, bot links, enabled flags, hash;
  * the rendered page (scripts on): tiles are `#uslugi-tiles > [data-uslugi-id]`; the subscription tile is first and bigger,
    its price = catalog = services.js, its button leads to the subscription card; the number of tiles = 1 + services + bundles + backlog;
    `enabled=false` and backlog tiles say «скоро» and have neither price nor button; an enabled tile carries the price, the button
    «Оплатить <цена>» (opens the site-checkout form inside the tile) and the second way «Или заказать в боте MAX» with
    `?start=usl-<id>`; the service disclaimer is rendered on the tile; the tiles follow the catalog when it changes (the copy is
    intercepted: a service switched off loses the button and the price — the site half of the pay kill switch); no amount
    outside the catalog;
  * the site-checkout form: e-mail + consent checkbox with a link to the offer section; a submit with an empty/invalid e-mail
    shows the error and calls nothing; a valid submit (fetch mocked in the page) posts to the order API exactly once with the
    catalog service id, the consent version and a UUID idempotency key, then stores the return key for the success page;
  * the menu item of the rieltor tab (label = RIELTOR_LABEL of scripts/build_chrome.py, «Для риелторов») is on every page with the
    shared header, highlighted (aria-current) only on /rieltor/; the menu equals tests/fixtures/menu.json, «Тарифы» and «Об авторе»
    are gone from header and footer; the subscription tile links to /#service-rieltor (the catalog's /services/ url through the redirect map);
  * hygiene: no page error, no CSP violation, no foreign request, no call of the order API without a submit,
    no horizontal overflow at 390/901/1024/1440 px, links of the tiles go only to the site itself or to max.ru.

How the next suite finds things (for tools/dev/rieltor_eval/suites/_uslugi_site.py):
  tile:            `#uslugi-tiles > [data-uslugi-id]`   attributes data-uslugi-id, data-enabled ("1"/"0"), data-kind (subscription|service|bundle|backlog)
  title / price:   `.rl-title` / `.rl-price` (absent on «скоро» tiles)
  «скоро» label:   `.rl-soon` (text «скоро»); enabled tile has none; a «скоро» tile has no `a` and no `button` inside
  demo button:     `button.rl-btn-demo` («Демонстрация услуги») on the tiles of DEMO_IDS, opens the modal of rieltor/demo/demo.js
  pay button:      the only `button.rl-btn-pay` of the tile («Оплатить <цена>»), opens `.rl-pay` with `.rl-pay-email`,
                   `.rl-pay-check` and the submit `button[type=submit]`
  bot link:        `.rl-alt a` («Или заказать в боте MAX», `?start=usl-<id>`)
Last line: RIELTOR-TAB status=ok|fail cases=N pass=K skip=S
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
from v2_gate import Served, block_metrika, METRIKA, settle   # noqa: E402

NB = " "
API = "https://api.ai-vibes.ru"
BOT = "https://max.ru/id644404692540_3_bot?start="
PAGE = "/rieltor/"
KIT_DEFAULT = Path(os.path.expanduser("~")) / ".claude" / "0 ProEKTi" / "client-agent-kit-rl-uslugi"
MARK_B, MARK_E = "<!-- USLUGI:BEGIN -->", "<!-- USLUGI:END -->"
PAY_NOTE = "закажите в боте"
DEMO_IDS = {"spravka-cena", "yurproverka", "foto-plan", "dkp", "predv-dkp", "invest-podbor", "yurproverka-arenda", "arenda"}   # tiles with the «Демонстрация услуги» button, including the rent demos of 2026-12-03
CONSENT_VERSION = "uslugi-site-v3-2026-11"

SKIP = object()
CASES: list[tuple[str, object, bool]] = []     # (id, function, needs_browser)


def case(cid: str, browser: bool = False):
    def deco(fn):
        CASES.append((cid, fn, browser))
        return fn
    return deco


# ------------------------------------------------------------------------------------------------ data
def read(rel: str) -> str:
    return (ROOT / rel).read_bytes().decode("utf-8")


def rieltor_label() -> str:
    """The label of the rieltor tab is one constant of scripts/build_chrome.py (RIELTOR_LABEL); the tests read it from there."""
    m = re.search(r"""^RIELTOR_LABEL\s*=\s*["']([^"']+)["']""", (ROOT / "scripts" / "build_chrome.py").read_text(encoding="utf-8"), re.M)
    assert m, "scripts/build_chrome.py has no RIELTOR_LABEL constant"
    return m.group(1)


def menu_ref() -> dict:
    return json.loads((HERE / "fixtures" / "menu.json").read_text(encoding="utf-8"))


def redirect_target(url: str) -> str:
    """Where tests/fixtures/redirects.json sends an old address (/services/#anchor, /about.html); other addresses stay."""
    path, hash_, frag = url.partition("#")
    m = json.loads((HERE / "fixtures" / "redirects.json").read_text(encoding="utf-8")).get(path)
    if not m:
        return url
    return m["anchors"].get(hash_ + frag, m["default"]) if frag else m["default"]


def parse_catalog_js(text: str) -> dict:
    key = "window.USLUGI_CATALOG = "
    i = text.index(key) + len(key)
    obj, _ = json.JSONDecoder().raw_decode(text[i:])
    return obj


def catalog() -> dict:
    return parse_catalog_js(read("uslugi.catalog.js"))


# R5 (PO 2026-12-17): the site replaces the first sentence of these disclaimers (rieltor.js DISCLAIMER_FIRST, mirror of the
# bot's stavka_arendy.disclaimer in mode all); the catalog copy itself stays equal to the kit catalog.
DISCLAIMER_FIRST = {"stavka-arendy": "26 крупных городов России: Москва, Санкт-Петербург, Казань, Самара и другие; если вашего города в списке нет, оплату вернём."}


# Р-2 (18.12): mirror of the kit invest_cities.disclaimer in mode all (rieltor.js INVEST_ALL).
INVEST_ALL = {"id": "invest-podbor", "anchor": "в Самаре (другие города позже)", "city": "в одном городе России",
              "note": "В небольших городах объявлений бывает мало — тогда у квартиры не будет ставки, это видно в отчёте."}


def invest_all(d: str) -> str:
    if INVEST_ALL["anchor"] not in d:
        return d
    r = d.replace(INVEST_ALL["anchor"], INVEST_ALL["city"], 1)
    m = re.match(r"^[^.!?]*[.!?]\s+", r)
    return f"{r[:m.end()]}{INVEST_ALL['note']} {r[m.end():]}" if m else f"{r} {INVEST_ALL['note']}"


def shown_disclaimer(s: dict) -> str:
    d, first = str(s.get("disclaimer") or ""), DISCLAIMER_FIRST.get(s.get("id"))
    if s.get("id") == INVEST_ALL["id"] and d:
        return invest_all(d)
    if not first or not d:
        return d
    m = re.match(r"^[^.!?]*[.!?]\s+", d)
    return f"{first} {d[m.end():]}" if m else first


def canonical_sha(copy_obj: dict) -> str:
    d = copy.deepcopy(copy_obj)
    d.pop("sha256", None)
    d["subscription"].pop("price_label", None)
    for s in d["services"]:
        s.pop("price_label", None)
    return hashlib.sha256((json.dumps(d, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")).hexdigest()


def services_js_price(sid: str) -> str:
    m = re.search(r'id:\s*"' + re.escape(sid) + r'".*?priceLabel:\s*\{\s*ru:\s*"([^"]+)"', read("services.js"), re.S)
    assert m, f"services.js has no priceLabel of {sid}"
    return m.group(1)


def flat(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace(NB, " ").replace(" ", " ")).strip()


def expected_tiles(cat: dict) -> list[dict]:
    sub = cat["subscription"]
    sub_open = sub.get("enabled", True) is not False
    sub_tile = dict(id=sub["id"], kind="subscription", enabled=sub_open, title=sub["title"],
                    price=sub["price_label"] if sub_open else None, href=redirect_target(sub["url"]) if sub_open else None)
    out = [sub_tile] if sub_open else []
    for s in cat["services"]:
        out.append(dict(id=s["id"], kind="service", enabled=bool(s["enabled"]), title=s["title"],
                        price=s["price_label"] if s["enabled"] else None,
                        href=cat["bot_link_prefix"] + "usl-" + s["id"] if s["enabled"] else None))
    for b in cat.get("bundles", []):
        # a bundle tile is checked as enabled/soon only: the copies carry no price_label for bundles yet
        out.append(dict(id=b["id"], kind="bundle", enabled=bool(b["enabled"]), title=b["title"], price=None, href=None))
    for b in cat["backlog"]:
        out.append(dict(id=b["id"], kind="backlog", enabled=False, title=b["title"], price=None, href=None))
    if not sub_open:                       # a closed subscription goes last, «скоро», no price, no link (Inna 2026-11-08)
        out.append(sub_tile)
    return out


def sub_open() -> bool:
    return catalog()["subscription"].get("enabled", True) is not False


class Fallback(HTMLParser):
    """Reads the static list between the markers: <li class="uslugi-tile" data-uslugi-id data-enabled>."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self.ul, self._li, self._cls = [], {}, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "ul":
            self.ul = a
        elif tag == "li":
            self._li = dict(id=a.get("data-uslugi-id"), cls=a.get("class", ""), enabled=a.get("data-enabled"), title="", price=None,
                            soon=False, href=None, btn=None)
            self.items.append(self._li)
        elif tag == "span" and self._li is not None:
            self._cls = a.get("class", "")
        elif tag == "a" and self._li is not None:
            self._li["href"] = a.get("href")
            self._cls = "btn"

    def handle_endtag(self, tag):
        if tag in ("span", "a"):
            self._cls = None
        elif tag == "li":
            self._li = None

    def handle_data(self, data):
        if self._li is None or self._cls is None:
            return
        if "uslugi-title" in self._cls:
            self._li["title"] += data
        elif "uslugi-price" in self._cls:
            self._li["price"] = (self._li["price"] or "") + data
        elif "uslugi-soon" in self._cls:
            self._li["soon"] = True
        elif self._cls == "btn":
            self._li["btn"] = (self._li["btn"] or "") + data


def fallback_block() -> str:
    page = read("rieltor/index.html")
    assert page.count(MARK_B) == 1 and page.count(MARK_E) == 1, "markers of the generated list are missing"
    return page[page.index(MARK_B) + len(MARK_B):page.index(MARK_E)]


# ------------------------------------------------------------------------------------------------ static cases
@case("copy.hash_canonical")
def _(ctx):
    c = catalog()
    assert c.get("sha256") == canonical_sha(c), f"sha256 of the copy {c.get('sha256')} != canonical {canonical_sha(c)}"


@case("copy.equals_kit")
def _(ctx):
    kit = Path(os.environ.get("USLUGI_KIT_ROOT") or KIT_DEFAULT)
    src = kit / "catalog" / "uslugi.json"
    if not src.is_file():
        return SKIP
    kdata = json.loads(src.read_text(encoding="utf-8"))
    cdata = catalog()

    def _fmt_price(kop: int) -> str:
        if type(kop) is not int or kop < 0:
            return f"<bad price_kop {kop!r}>"
        rub, k = divmod(kop, 100)
        s = f"{rub:,}".replace(",", NB)
        if k:
            s += f",{k:02d}"
        return s + NB + "₽"

    _MISSING = object()
    # Named exceptions: (section_or_service, field) -> (expected_in_kit, expected_on_site, reason)
    FIELD_EXCEPTIONS = {
        ("stavka-arendy", "precheck"): (["city"], [], "site catalog predates city precheck"),
        ("invest-podbor", "precheck"): (["city"], [], "site catalog predates city precheck"),
        ("params", "stray_file_mode"): ("keep", _MISSING, "bot-only intake param not in site copy"),
        ("subscription", "url"): (
            "/services/#service-rieltor",
            "https://max.ru/id644404692540_3_bot?start=zayavka-rieltor",
            "site links directly to bot request (04.12)",
        ),
        ("subscription", "decision"): (
            "2026-12-19 20:15 · SETUP-RIELTOR-PRICE",
            "2026-12-04 20:22",
            "sborka-2 carries 19.12 decision, site carries 04.12 decision",
        ),
    }
    # Named services omitted from site copy: id -> (must_be_hidden, reason)
    OMITTED_SERVICES = {
        "stroi-id": (False, "construction service lives on products.html (PO 07.12)"),
        "stroi-rd": (False, "construction service lives on products.html (PO 07.12)"),
        "legko-o-slozhnom": (True, "hidden in bot catalog"),
        "arenda-v2": (True, "hidden in bot catalog"),
        "dogovory-agenta": (True, "hidden in bot catalog"),
        "obyavlenie-arenda": (True, "hidden in bot catalog, shown via BOT_ONLY"),
    }
    errs: list[str] = []

    def _check_field(scope: str, field: str, kval, sval):
        exc = FIELD_EXCEPTIONS.get((scope, field))
        if exc is not None:
            exp_k, exp_s, _why = exc
            if kval == sval:
                errs.append(f"{scope}.{field}: exception no longer needed (both={kval!r})")
            elif kval != exp_k or sval != exp_s:
                errs.append(
                    f"{scope}.{field}: exception drifted: kit={kval!r} (expected {exp_k!r}), "
                    f"site={sval!r} (expected {exp_s!r})"
                )
            return
        if kval != sval:
            errs.append(f"{scope}.{field}: kit={kval!r} != site={sval!r}")

    if "sha256" not in cdata:
        errs.append("site.sha256: missing source catalog signature")
    if set(cdata) - {"sha256"} != set(kdata):
        errs.append(f"top-level keys: kit={sorted(kdata)} != site={sorted(set(cdata) - {'sha256'})}")

    for top in sorted(set(kdata) & set(cdata)):
        if top in ("services", "params", "subscription", "sha256"):
            continue
        if kdata[top] != cdata[top]:
            errs.append(f"{top}: kit={kdata[top]!r} != site={cdata[top]!r}")

    if "params" in kdata and "params" in cdata:
        for pkey in sorted(set(kdata["params"]) | set(cdata["params"])):
            _check_field("params", pkey, kdata["params"].get(pkey, _MISSING), cdata["params"].get(pkey, _MISSING))

    if "subscription" in kdata and "subscription" in cdata:
        ksub, csub = kdata["subscription"], cdata["subscription"]
        if csub.get("price_label") != _fmt_price(csub.get("price_kop")):
            errs.append(f"subscription.price_label: {csub.get('price_label')!r} != {_fmt_price(csub.get('price_kop'))!r}")
        for skey in sorted(set(ksub) | (set(csub) - {"price_label"})):
            _check_field("subscription", skey, ksub.get(skey, _MISSING), csub.get(skey, _MISSING))

    if "services" in kdata and "services" in cdata:
        k_by_id = {s["id"]: s for s in kdata["services"]}
        c_by_id = {s["id"]: s for s in cdata["services"]}
        for sid, (must_hidden, _why) in OMITTED_SERVICES.items():
            if sid not in k_by_id:
                errs.append(f"services.{sid}: omitted exception missing from kit")
            if sid in c_by_id:
                errs.append(f"services.{sid}: omitted exception appeared on site")
            if must_hidden and sid in k_by_id and k_by_id[sid].get("hidden") is not True:
                errs.append(f"services.{sid}.hidden: expected True, got {k_by_id[sid].get('hidden')!r}")

        k_order = [s["id"] for s in kdata["services"] if s["id"] not in OMITTED_SERVICES]
        c_order = [s["id"] for s in cdata["services"]]
        if k_order != c_order:
            errs.append(f"services order/set: kit={k_order} != site={c_order}")

        for sid in [i for i in c_order if i in k_by_id]:
            ks, cs_ = k_by_id[sid], c_by_id[sid]
            if cs_.get("price_label") != _fmt_price(cs_.get("price_kop")):
                errs.append(f"{sid}.price_label: {cs_.get('price_label')!r} != {_fmt_price(cs_.get('price_kop'))!r}")
            for field in sorted(set(ks) | (set(cs_) - {"price_label"})):
                _check_field(sid, field, ks.get(field, _MISSING), cs_.get(field, _MISSING))

    assert not errs, "; ".join(errs)


@case("fallback.equals_catalog")
def _(ctx):
    cat = catalog()
    p = Fallback()
    p.feed(fallback_block())
    exp = expected_tiles(cat)
    assert [i["id"] for i in p.items] == [e["id"] for e in exp], f"ids/order: {[i['id'] for i in p.items]}"
    for it, e in zip(p.items, exp):
        assert flat(it["title"]) == flat(e["title"]), f"{e['id']}: title {it['title']!r}"
        assert (it["enabled"] == "1") == e["enabled"] or e["kind"] == "subscription", f"{e['id']}: enabled flag {it['enabled']!r}"
        if (e["kind"] == "subscription" and e["enabled"]) or e["enabled"]:
            assert it["price"] == e["price"], f"{e['id']}: price {it['price']!r} != {e['price']!r}"
            assert it["href"] == e["href"], f"{e['id']}: href {it['href']!r} != {e['href']!r}"
        else:
            assert it["soon"] and it["price"] is None and it["href"] is None, f"{e['id']}: a soon tile must have no price and no link"
    for s in cat["services"]:
        if s.get("disclaimer"):
            assert shown_disclaimer(s) in fallback_block(), f"{s['id']}: the disclaimer is missing from the fallback block"


@case("fallback.hash_matches_copy")
def _(ctx):
    p = Fallback()
    p.feed(fallback_block())
    assert p.ul.get("data-uslugi-sha256") == catalog()["sha256"], "hash of the fallback list differs from the copy"
    assert p.ul.get("data-uslugi-version") == catalog()["version"], "version of the fallback list differs from the copy"


@case("page.fallback_inside_main_with_h1")
def _(ctx):
    page = read("rieltor/index.html")
    m = re.search(r"<main[^>]*>(.*)</main>", page, re.S)
    assert m and MARK_B in m.group(1), "the generated list must sit inside <main>"
    assert len(re.findall(r"<h1[ >]", page)) == 1, "exactly one h1"
    assert 'src="/uslugi.catalog.js' in page and 'src="/rieltor/rieltor.js' in page, "catalog copy and rieltor.js must be loaded"


@case("copy.price_label_is_formatted")
def _(ctx):
    c = catalog()
    for x in [c["subscription"]] + c["services"]:
        rub, k = divmod(x["price_kop"], 100)
        assert x["price_label"] == f"{rub:,}".replace(",", NB) + (f",{k:02d}" if k else "") + NB + "₽", x["price_label"]


@case("menu.item_on_every_chrome_page")
def _(ctx):
    import build_chrome
    label = rieltor_label()
    assert label == "Для риелторов", f"RIELTOR_LABEL is {label!r}, expected «Для риелторов»"
    ref = menu_ref()
    want = [(i["href"], label if i["href"] == PAGE else i["label"]) for i in ref["items"]]
    pages = build_chrome.pages()
    assert "rieltor/index.html" in pages, "rieltor/index.html is not in the shared header's page list"
    bad = []
    for rel in pages:
        nav = re.search(r'<nav class="chrome-nav".*?</nav>', read(rel), re.S)
        links = re.findall(r'<a href="([^"]+)"( aria-current="page")?>([^<]+)</a>', nav.group(0)) if nav else []
        got = [(x[0], x[2]) for x in links]
        if got != want:
            bad.append(f"{rel}: menu {got} != {want}")
        cta = re.search(r'<a class="chrome-cta" href="([^"]+)">([^<]+)</a>', read(rel))
        if not cta or (cta.group(1), cta.group(2)) != (ref["cta"]["href"], ref["cta"]["label"]):
            bad.append(f"{rel}: cta {cta.groups() if cta else None}")
    assert not bad, "; ".join(bad[:4])


@case("menu.current_only_on_rieltor")
def _(ctx):
    import build_chrome
    label = rieltor_label()
    assert "rieltor/index.html" in build_chrome.pages(), "rieltor/index.html is not in the shared header's page list"
    bad = []
    for rel in build_chrome.pages():
        text = read(rel)
        for scope, rx in (("nav", r'<nav class="chrome-nav".*?</nav>'), ("panel", r'<div class="chrome-panel".*?</div>')):
            m = re.search(rx, text, re.S)
            cur = re.findall(r'<a href="([^"]+)" aria-current="page">([^<]+)</a>', m.group(0)) if m else []
            if rel == "rieltor/index.html":
                if cur != [(PAGE, label)]:
                    bad.append(f"{rel} {scope}: current={cur}")
            elif any(x[1] == label for x in cur):
                bad.append(f"{rel} {scope}: «{label}» is highlighted")
    assert not bad, "; ".join(bad[:4])


@case("menu.footer_has_link")
def _(ctx):
    foot = re.search(r'<footer class="chrome-foot".*?</footer>', read("index.html"), re.S).group(0)
    assert f'<a href="{PAGE}">{rieltor_label()}</a>' in foot, "footer section list has no link to /rieltor/"
    assert "Тарифы" not in foot and "Об авторе" not in foot, "«Тарифы» / «Об авторе» must leave the footer"
    assert 'href="/services/' not in foot and 'href="/about.html' not in foot, "the footer still links to /services/ or /about.html"


@case("build.chrome_id_is_current")
def _(ctx):
    import build_chrome
    bid = build_chrome.build_id()
    for rel in ("rieltor/index.html", "index.html"):
        assert f'<meta name="build" content="{bid}" />' in read(rel), f"{rel}: build id is not {bid} (run scripts/build_chrome.py --write)"


@case("subscription.price_equals_catalog_and_services_js")
def _(ctx):
    c = catalog()
    sub = c["subscription"]
    assert sub["id"] == "setup-rieltor"
    assert flat(sub["price_label"]) == flat(services_js_price("setup-rieltor")), \
        f"catalog {sub['price_label']!r} != services.js {services_js_price('setup-rieltor')!r}"
    assert sub["price_kop"] == 2500000  # PO 2026-12-04 M6-2-B: one-time setup, not the 10 RUB check price


@case("subscription.target_card_exists")
def _(ctx):
    url = catalog()["subscription"]["url"]
    # PO 2026-12-04 M6-2-B: the tile asks in MAX. It does not open site payment and does not point at /rieltor/.
    assert url == "https://max.ru/id644404692540_3_bot?start=zayavka-rieltor", url
    assert redirect_target(url) == url
    assert 'data-service-id="setup-rieltor"' not in read("index.html").replace('data-consent-for="setup-rieltor"', "")


# ------------------------------------------------------------------------------------------------ browser plumbing
class View:
    def __init__(self, br, base, width=1440, height=900, js=True, cat_text=None):
        self.base = base
        self.ctx = br.new_context(viewport={"width": width, "height": height}, locale="ru-RU", java_script_enabled=js)
        host = urlparse(base).netloc
        keep = re.escape(host) + r"|127\.0\.0\.1|localhost"
        self.foreign, self.api, self.errors, self.csp = [], [], [], []
        self.ctx.route(API + "/**", lambda r: (self.api.append(r.request.url), r.fulfill(status=404, body="{}")))
        block_metrika(self.ctx)

        self.ctx.route(re.compile(rf"^https?://(?!(?:{keep})(?:[:/]|$))(?!api\.ai-vibes\.ru)"), lambda r: (
            None if METRIKA.search(r.request.url) else self.foreign.append(r.request.url), r.abort()))
        if cat_text is not None:
            self.ctx.route(re.compile(r"/uslugi\.catalog\.js(\?.*)?$"),
                           lambda r: r.fulfill(status=200, content_type="application/javascript", body=cat_text))
        self.pg = self.ctx.new_page()
        self.pg.add_init_script("document.addEventListener('securitypolicyviolation', e => { (window.__csp = window.__csp || []).push(e.violatedDirective + ' ' + e.blockedURI); });")
        self.pg.on("pageerror", lambda e: self.errors.append(str(e)[:120]))
        self.pg.on("console", lambda m: self.errors.append("console:" + m.text[:120]) if m.type == "error" else None)

    def goto(self, path=PAGE):
        self.pg.goto(self.base + path, wait_until="load")
        settle(self.pg, 300)
        try:
            self.csp = self.pg.evaluate("window.__csp || []")
        except Exception:
            self.csp = []

    def tiles(self):
        return self.pg.evaluate("""() => [...document.querySelectorAll('#uslugi-tiles > [data-uslugi-id]')].map(e => {
          const r = e.getBoundingClientRect(), t = e.querySelector('.rl-title'), p = e.querySelector('.rl-price'), s = e.querySelector('.rl-soon');
          return {id: e.dataset.uslugiId, enabled: e.dataset.enabled, kind: e.dataset.kind, title: t ? t.textContent : null,
            titleSize: t ? parseFloat(getComputedStyle(t).fontSize) : 0, price: p ? p.textContent : null, soon: s ? s.textContent.trim() : null,
            links: [...e.querySelectorAll('a')].map(a => ({text: a.textContent.trim(), href: a.getAttribute('href'), cls: a.className, rel: a.rel})),
            buttons: e.querySelectorAll('button').length, pay: e.querySelectorAll('button.rl-btn-pay').length,
            demo: e.querySelectorAll('button.rl-btn-demo').length, w: r.width, h: r.height, x: r.x, y: r.y, text: e.innerText}; })""")

    def close(self):
        self.ctx.close()


def tiles_of(v: View):
    v.goto()
    t = v.tiles()
    assert t, "no tiles in #uslugi-tiles: the page is not rendered from the catalog"
    return t


# ------------------------------------------------------------------------------------------------ rendered-page cases
@case("render.tiles_present", browser=True)
def _(ctx):
    t = tiles_of(View(ctx.br, ctx.base))
    assert t, "no tiles in #uslugi-tiles: the page is not rendered from the catalog"


@case("render.count_is_sub_plus_services_plus_bundles_plus_backlog", browser=True)
def _(ctx):
    cat = catalog()
    t = tiles_of(View(ctx.br, ctx.base))
    n = 1 + len(cat["services"]) + len(cat.get("bundles", [])) + len(cat["backlog"]) + 1
    assert len(t) == n, f"{len(t)} tiles, expected {n}"


@case("render.ids_and_kinds_in_catalog_order", browser=True)
def _(ctx):
    exp = expected_tiles(catalog())
    # 2026-12-02 (rieltor-sections, live since 1decb22): rieltor.js regroups the tiles - open subscription, «Продажа»,
    # «Аренда», «Другие услуги» - keeping the catalog order inside each group (placeOf in rieltor.js)
    sale = ['spravka-cena', 'yurproverka', 'foto-plan', 'dkp', 'predv-dkp']
    rent = ['arenda', 'invest-podbor', 'yurproverka-arenda', 'stavka-arendy']
    def place(e):
        if e["kind"] == "subscription" and e["enabled"]: return 0
        if e["kind"] == "service" and e["id"] in sale: return 1
        if e["kind"] == "service" and e["id"] in rent: return 2
        return 3
    exp = sorted(exp, key=place)                       # stable: catalog order inside a group
    # BOT_ONLY.on=true adds obyavlenie-arenda last in «Аренда» (before «Другие услуги»)
    last_rent = max(i for i, e in enumerate(exp) if e["kind"] == "service" and e["id"] in rent)
    exp.insert(last_rent + 1, {"id": "obyavlenie-arenda", "kind": "service"})
    t = tiles_of(View(ctx.br, ctx.base))
    assert [(x["id"], x["kind"]) for x in t] == [(e["id"], e["kind"]) for e in exp], [(x["id"], x["kind"]) for x in t]


@case("render.fallback_replaced_not_duplicated", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base)
    v.goto()
    left = v.pg.evaluate("document.querySelectorAll('.uslugi-fallback').length")
    ids = v.pg.evaluate("[...document.querySelectorAll('[data-uslugi-id]')].length")
    assert left == 0 and ids == len(catalog()["services"]) + len(catalog().get("bundles", [])) + len(catalog()["backlog"]) + 2, f"fallback lists={left}, tiles with id={ids}"


@case("subscription.first_and_larger", browser=True)
def _(ctx):
    t = tiles_of(View(ctx.br, ctx.base))
    if not sub_open():                     # closed: the last tile, marked «скоро», nothing to buy
        assert t and t[-1]["id"] == "setup-rieltor" and t[-1]["kind"] == "subscription", "a closed subscription is not last"
        assert t[-1]["soon"] == "скоро" and t[-1]["enabled"] == "0", t[-1]
        return
    assert t and t[0]["id"] == "setup-rieltor" and t[0]["kind"] == "subscription", "the subscription tile is not first"
    others = [x for x in t[1:] if x["w"] > 0]
    assert others, "no other tiles"
    assert t[0]["w"] >= 1.5 * max(x["w"] for x in others), f"width {t[0]['w']} is not clearly larger than {max(x['w'] for x in others)}"
    assert t[0]["titleSize"] > max(x["titleSize"] for x in others if x["titleSize"]), "subscription title is not the biggest"
    assert all(x["y"] >= t[0]["y"] for x in others), "a tile is above the subscription tile"


@case("subscription.price_and_button", browser=True)
def _(ctx):
    cat = catalog()
    if not sub_open():
        s = tiles_of(View(ctx.br, ctx.base))[-1]
        assert s["price"] is None and not s["links"] and s["buttons"] == 0, f"a closed subscription sells: {s}"
        return
    s = tiles_of(View(ctx.br, ctx.base))[0]
    assert flat(s["price"] or "") == flat(services_js_price("setup-rieltor")) == flat(cat["subscription"]["price_label"]), f"price {s['price']!r}"
    assert s["price"] == cat["subscription"]["price_label"], "tile price must be the catalog string byte for byte (NBSP)"
    assert len(s["links"]) == 1 and s["links"][0]["href"] == redirect_target(cat["subscription"]["url"]), f"links {s['links']}"
    assert s["links"][0]["text"], "button without a text"


@case("enabled.price_pay_button_and_bot_link", browser=True)
def _(ctx):
    cat = catalog()
    t = {x["id"]: x for x in tiles_of(View(ctx.br, ctx.base))}
    seen = 0
    for s in cat["services"]:
        if not s["enabled"]:
            continue
        seen += 1
        x = t[s["id"]]
        assert x["enabled"] == "1" and x["price"] == s["price_label"], f"{s['id']}: price {x['price']!r}"
        assert x["pay"] == 1, f"{s['id']}: expected the single pay button, pay={x['pay']}"
        want_demo = 1 if s["id"] in DEMO_IDS else 0   # 2026-11-24: «Демонстрация услуги» opens the chat demo (rieltor/demo/)
        assert x["demo"] == want_demo and x["buttons"] == 1 + want_demo, f"{s['id']}: buttons={x['buttons']} demo={x['demo']}"
        assert "Оплатить" in x["text"] and s["price_label"] in x["text"], f"{s['id']}: no «Оплатить <цена>» on the tile"
        alt = [a for a in x["links"] if a["href"] == cat["bot_link_prefix"] + "usl-" + s["id"]]
        assert len(alt) == 1 and "в боте" in alt[0]["text"], f"{s['id']}: the bot link as the second way {x['links']}"
        assert "noopener" in alt[0]["rel"], "external link without rel=noopener"
        assert x["soon"] is None, "an enabled tile must not say «скоро»"
    assert seen >= 1, "the catalog has no enabled service"


@case("disabled.soon_without_button_or_price", browser=True)
def _(ctx):
    cat = catalog()
    t = {x["id"]: x for x in tiles_of(View(ctx.br, ctx.base))}
    seen = 0
    for s in cat["services"]:
        if s["enabled"]:
            continue
        seen += 1
        x = t[s["id"]]
        assert x["enabled"] == "0" and x["soon"] == "скоро", f"{s['id']}: soon={x['soon']!r} enabled={x['enabled']!r}"
        assert not x["links"] and x["buttons"] == 0, f"{s['id']}: has a button or link {x['links']}"
        assert x["price"] is None and "₽" not in x["text"], f"{s['id']}: shows a price"
    # 2026-12-02: every service of the catalog is open (arenda, yurproverka-arenda opened); the «скоро» look is still
    # checked on the closed bundle and the backlog tiles (backlog.soon_without_button_or_price)
    assert seen >= 1 or all(s["enabled"] for s in cat["services"])


@case("backlog.soon_without_button_or_price", browser=True)
def _(ctx):
    cat = catalog()
    t = {x["id"]: x for x in tiles_of(View(ctx.br, ctx.base))}
    for b in cat["backlog"]:
        x = t[b["id"]]
        assert x["kind"] == "backlog" and x["enabled"] == "0" and x["soon"] == "скоро", f"{b['id']}: {x['kind']} {x['soon']!r}"
        assert not x["links"] and x["buttons"] == 0 and x["price"] is None and "₽" not in x["text"], f"{b['id']}: button or price"
        assert flat(x["title"] or "") == flat(b["title"])


@case("render.follows_catalog_when_it_changes", browser=True)
def _(ctx):
    cat = copy.deepcopy(catalog())
    for s in cat["services"]:
        s["enabled"] = s["id"] == "yurproverka"
    cat["backlog"] = cat["backlog"][:1]
    key = "window.USLUGI_CATALOG = "
    text = read("uslugi.catalog.js")
    head, tail = text[:text.index(key)], text[text.index(key):]
    _, end = json.JSONDecoder().raw_decode(tail[len(key):])
    new = head + key + json.dumps(cat, ensure_ascii=False) + tail[len(key) + end:]
    t = {x["id"]: x for x in tiles_of(View(ctx.br, ctx.base, cat_text=new))}
    assert len(t) == 1 + len(cat["services"]) + len(cat.get("bundles", [])) + 1 + 1, f"{len(t)} tiles after the catalog changed"
    y = t["yurproverka"]
    assert y["enabled"] == "1" and y["price"] == cat["services"][1]["price_label"], y
    assert any(a["href"].endswith("?start=usl-yurproverka") for a in y["links"]) and y["pay"] == 1 and y["buttons"] == 1 + y["demo"], y
    sp = t["spravka-cena"]
    assert sp["soon"] == "скоро" and not sp["links"] and sp["price"] is None and sp["buttons"] == 0, sp   # the site half of the kill switch


@case("page.pay_note_site_or_bot", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base)
    v.goto()
    body = flat(v.pg.inner_text("main")).lower()
    assert "оплатить можно прямо на сайте" in body, "the page does not say the services can be paid on the site"
    enabled = [x for x in v.tiles() if x["enabled"] == "1" and x["kind"] in ("service", "bundle") and x["id"] != "obyavlenie-arenda"]
    assert enabled and all(PAY_NOTE in flat(x["text"]).lower() for x in enabled), "an enabled tile lacks the both-ways note"


@case("page.no_amount_outside_catalog", browser=True)
def _(ctx):
    cat = catalog()
    allowed = {flat(x["price_label"]) for x in [cat["subscription"]] + cat["services"]}
    v = View(ctx.br, ctx.base)
    v.goto()
    main = flat(v.pg.inner_text("main"))
    # D-2 table (.rl-compare) is hand-written page copy, not a catalog position: its amounts are allowed as written
    compare = v.pg.evaluate("() => { const t = document.querySelector('.rl-compare'); return t ? t.innerText : ''; }")
    allowed |= set(re.findall(r"\d[\d ]*\d ?₽|\d ?₽", flat(compare)))
    found = set(re.findall(r"\d[\d ]*\d ?₽|\d ?₽", main))
    extra = {flat(x) for x in found} - allowed
    assert not extra, f"amounts not in the catalog: {sorted(extra)}"


@case("page.links_only_site_or_max", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base)
    v.goto()
    hrefs = v.pg.evaluate("[...document.querySelectorAll('main a[href]')].map(a => a.getAttribute('href'))")
    bad = [h for h in hrefs if not (h.startswith("/") or h.startswith("#") or urlparse(h).netloc == "max.ru")]
    assert hrefs and not bad, f"links: {bad}"


@case("page.hygiene_no_errors_csp_foreign_api", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base)
    v.goto()
    v.tiles()
    assert not v.errors, f"page errors: {v.errors[:3]}"
    assert not v.csp, f"CSP violations: {v.csp[:3]}"
    assert not v.foreign, f"foreign requests: {v.foreign[:3]}"
    assert not v.api, f"the order API was called: {v.api[:3]}"


@case("pay.disclaimer_on_enabled_tile", browser=True)
def _(ctx):
    cat = catalog()
    v = View(ctx.br, ctx.base)
    v.goto()
    for s in cat["services"]:
        if not s.get("disclaimer"):
            continue
        x = v.pg.locator(f'[data-uslugi-id="{s["id"]}"]')
        assert x.count() == 1, s["id"]
        shown = flat(x.locator(".rl-disclaimer").inner_text() if x.locator(".rl-disclaimer").count() else "")
        if s["enabled"]:
            assert shown == flat(shown_disclaimer(s)), f"{s['id']}: disclaimer {shown!r}"
        else:
            assert not shown, f"{s['id']}: a disabled tile shows the disclaimer"


MOCK_FETCH = """
(() => {
  // the call log lives in sessionStorage: a successful answer makes rieltor.js navigate away
  // (to payment_url), which restarts init scripts and would wipe a window log
  const log = () => { try { return JSON.parse(sessionStorage.getItem('av-mock-calls') || '[]'); } catch (e) { return []; } };
  window.fetch = (url, opts) => {
    try { sessionStorage.setItem('av-mock-calls', JSON.stringify(log().concat([{ url: String(url), opts: opts || {} }]))); } catch (e) {}
    return Promise.resolve({ ok: true, json: () => Promise.resolve({
      order: 'usl-1a2b3c4d', payment_url: 'https://max.ru/pay-stub', amount_kop: 1000, r: 'r0123456789abcdef'
    }) });
  };
})();
"""


def mock_calls(v: "View") -> list:
    return v.pg.evaluate("(() => { try { return JSON.parse(sessionStorage.getItem('av-mock-calls') || '[]'); } catch (e) { return []; } })()")


@case("pay.form_opens_and_validates_locally", browser=True)
def _(ctx):
    cat = catalog()
    sid = next(s["id"] for s in cat["services"] if s["enabled"])
    v = View(ctx.br, ctx.base)
    v.pg.add_init_script(MOCK_FETCH)
    v.goto()
    tile = v.pg.locator(f'[data-uslugi-id="{sid}"]')
    tile.locator("button.rl-btn-pay").click()
    settle(v.pg, 200)
    f = tile.locator(".rl-pay")
    assert f.count() == 1, "the pay form did not open inside the tile"
    assert tile.locator(".rl-pay-email").count() == 1 and tile.locator(".rl-pay-check").count() == 1, "no e-mail / consent inputs"
    offer = tile.locator(".rl-pay-consent a")
    assert offer.count() == 1 and offer.get_attribute("href") == "/oferta.html#uslugi", "the consent link must lead to the offer section"
    f.locator("button[type=submit]").click()
    settle(v.pg, 200)
    err = tile.locator(".rl-pay-err")
    assert err.is_visible() and "почт" in err.inner_text().lower(), f"no e-mail error: {err.inner_text()!r}"
    assert not mock_calls(v), "a submit with an empty e-mail must not call the API"


@case("pay.order_request_and_return_key", browser=True)
def _(ctx):
    cat = catalog()
    sid = next(s["id"] for s in cat["services"] if s["enabled"])
    v = View(ctx.br, ctx.base)
    # the mocked answer sends the page to payment_url (https is required by rieltor.js);
    # the stub is routed back here, otherwise the browser lands on a foreign error page
    # and the origin's sessionStorage (where the call log lives) is lost
    v.ctx.route("**/pay-stub*", lambda r: r.fulfill(status=302, headers={"Location": v.base + "/rieltor/"}))
    v.pg.add_init_script(MOCK_FETCH)
    v.goto()
    tile = v.pg.locator(f'[data-uslugi-id="{sid}"]')
    tile.locator("button.rl-btn-pay").click()
    settle(v.pg, 200)
    tile.locator(".rl-pay-email").fill("realtor@example.com")
    tile.locator(".rl-pay-check").check()
    tile.locator(".rl-pay button[type=submit]").click()
    v.pg.wait_for_url("**/rieltor/**", timeout=8000)
    settle(v.pg, 300)
    calls = mock_calls(v)
    assert len(calls) == 1, f"expected exactly one order request, got {len(calls)}"
    c = calls[0]
    assert c["url"] == API + "/api/uslugi-site/order", c["url"]
    assert c["opts"]["method"] == "POST", c["opts"]
    key = c["opts"]["headers"]["Idempotency-Key"]
    assert re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", key), f"not a UUID: {key!r}"
    body = json.loads(c["opts"]["body"])
    assert body == {"service": sid, "email": "realtor@example.com", "consent_version": CONSENT_VERSION}, body
    assert v.pg.evaluate("sessionStorage.getItem('av-uslugi-r:usl-1a2b3c4d')") == "r0123456789abcdef", \
        "the return key of the order was not stored for the success page"
    assert v.pg.evaluate("sessionStorage.getItem('av-uslugi-key:" + sid + "')") == key, "the idempotency key was not kept for a retry"
    assert not v.api, f"the order API was really called: {v.api[:2]}"


@case("pay.promo_code_in_request", browser=True)
def _(ctx):
    """15.11: the typed code goes to the order API as is (trimmed; the backend normalizes it), the hint promises
    the discount only conditionally (the code is checked on the server, never in the page), and the
    idempotency key of a code is its own and space/case-insensitive ("inna 150" == "INNA150")."""
    cat = catalog()
    svc = next(s for s in cat["services"] if s["enabled"] and s.get("promo_price_kop"))
    sid = svc["id"]
    v = View(ctx.br, ctx.base)
    v.ctx.route("**/pay-stub*", lambda r: r.fulfill(status=302, headers={"Location": v.base + "/rieltor/"}))
    v.pg.add_init_script(MOCK_FETCH)
    v.goto()
    tile = v.pg.locator(f'[data-uslugi-id="{sid}"]')
    tile.locator("button.rl-btn-pay").click()
    settle(v.pg, 200)
    hint = tile.locator(".rl-pay-promo-hint")
    assert tile.locator(".rl-pay-promo").count() == 1, "no promo code field in the pay form"
    assert not hint.is_visible(), "the promo hint shows without a code"
    tile.locator(".rl-pay-email").fill("realtor@example.com")
    tile.locator(".rl-pay-promo").fill(" inna 150 ")
    settle(v.pg, 100)
    ht = hint.inner_text()
    assert hint.is_visible() and ht.startswith("Если промокод действителен"), f"the hint must be conditional: {ht!r}"
    k = int(svc["promo_price_kop"])   # PO 2026-12-02 11:05: the promo price has kopecks since fffc350 (56,25 ₽), not only roubles
    want = f"{k // 100:,}".replace(",", " ") + (f",{k % 100:02d}" if k % 100 else "")
    assert re.search(want + r"\s?₽", ht.replace(NB, " ")), f"the hint lacks the promo price {want}: {ht!r}"
    tile.locator(".rl-pay-check").check()
    tile.locator(".rl-pay button[type=submit]").click()
    v.pg.wait_for_url("**/rieltor/**", timeout=8000)
    settle(v.pg, 300)
    calls = mock_calls(v)
    assert len(calls) == 1, f"expected exactly one order request, got {len(calls)}"
    body = json.loads(calls[0]["opts"]["body"])
    assert body.get("promo") == "inna 150", body
    key = calls[0]["opts"]["headers"]["Idempotency-Key"]
    assert v.pg.evaluate("sessionStorage.getItem('av-uslugi-key:" + sid + ":inna150')") == key, \
        "the key of a code must be stored under the normalized code"
    assert v.pg.evaluate("sessionStorage.getItem('av-uslugi-key:" + sid + "')") is None, "the code reused the no-code key"
    assert not v.api, f"the order API was really called: {v.api[:2]}"


@case("page.no_overflow_at_widths", browser=True)
def _(ctx):
    bad = []
    for w, h in ((390, 800), (901, 800), (1024, 800), (1440, 900)):
        v = View(ctx.br, ctx.base, width=w, height=h)
        v.goto()
        o = v.pg.evaluate("""() => { const de = document.documentElement;
          const nav = document.querySelector('.chrome-in'); return {sw: de.scrollWidth, iw: innerWidth, nav: nav ? nav.scrollWidth - nav.clientWidth : 0}; }""")
        if o["sw"] > o["iw"] or o["nav"] > 0:
            bad.append(f"{w}px: scrollWidth={o['sw']} nav-overflow={o['nav']}")
        v.close()
    assert not bad, "; ".join(bad)


@case("page.mobile_tiles_single_column", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base, width=390, height=800)
    v.goto()
    t = v.tiles()
    assert t and len({round(x["x"]) for x in t}) == 1, f"tiles are not in one column at 390px: {sorted({round(x['x']) for x in t})}"
    assert all(x["w"] <= 390 for x in t)


@case("page.no_script_shows_fallback", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base, js=False)
    v.goto()
    n = v.pg.evaluate("document.querySelectorAll('.uslugi-fallback li').length")
    vis = v.pg.evaluate("(() => { const u = document.querySelector('.uslugi-fallback'); return !!u && u.getBoundingClientRect().height > 0; })()")
    cat = catalog()
    assert n == 1 + len(cat["services"]) + len(cat.get("bundles", [])) + len(cat["backlog"]) and vis, f"fallback items={n} visible={vis}"


@case("menu.rieltor_item_in_browser", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base)
    v.goto(PAGE)
    label = rieltor_label()
    cur = v.pg.evaluate("[...document.querySelectorAll('.chrome-nav a[aria-current=page]')].map(a => a.textContent.trim() + '|' + a.getAttribute('href'))")
    assert cur == [f"{label}|/rieltor/"], f"highlighted: {cur}"
    v.goto("/")
    cur2 = v.pg.evaluate("[...document.querySelectorAll('.chrome-nav a[aria-current=page]')].map(a => a.textContent.trim())")
    assert cur2 == ["Помощник"], f"on / highlighted: {cur2}"
    labels = v.pg.evaluate("[...document.querySelectorAll('.chrome-nav a')].map(a => a.textContent.trim())")
    assert "Тарифы" not in labels and "Об авторе" not in labels, f"the header still has a removed item: {labels}"
    v.pg.click(".chrome-nav a[href='/rieltor/']")
    v.pg.wait_for_url("**/rieltor/")


@case("menu.mobile_panel_has_rieltor", browser=True)
def _(ctx):
    v = View(ctx.br, ctx.base, width=390, height=800)
    v.goto("/")
    v.pg.click("[data-menu-toggle]")
    v.pg.wait_for_timeout(300)
    assert v.pg.is_visible(".chrome-panel a[href='/rieltor/']"), f"the mobile menu has no «{rieltor_label()}»"


# ------------------------------------------------------------------------------------------------ runner
class Ctx:
    br = None
    base = ""


def ids_hash() -> str:
    return hashlib.sha256("\n".join(sorted(c[0] for c in CASES)).encode("utf-8")).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", nargs="?", default=None)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        for cid, _, _ in CASES:
            print(cid)
        print(f"CASES total={len(CASES)} sha256={ids_hash()}")
        return 0
    from playwright.sync_api import sync_playwright
    ok = fail = skip = 0
    failed: list[str] = []
    ctx = Ctx()
    with Served(a.base) as srv, sync_playwright() as p:
        ctx.base = srv.base
        ctx.br = p.chromium.launch()
        try:
            for cid, fn, _ in CASES:
                try:
                    r = fn(ctx)
                    if r is SKIP:
                        skip += 1
                        print(f"  SKIP {cid}", flush=True)
                    else:
                        ok += 1
                        print(f"  ok   {cid}", flush=True)
                except AssertionError as e:
                    fail += 1
                    failed.append(cid)
                    print(f"  FAIL {cid}: {str(e).strip().splitlines()[0][:220] if str(e).strip() else 'assert'}", flush=True)
                except Exception as e:
                    fail += 1
                    failed.append(cid)
                    msg = str(e).strip().splitlines()[0][:160] if str(e).strip() else ""
                    print(f"  FAIL {cid}: {type(e).__name__}: {msg}", flush=True)
        finally:
            ctx.br.close()
    print(f"RIELTOR-TAB status={'ok' if not fail else 'fail'} cases={len(CASES)} pass={ok} skip={skip}" + (f" fail={fail}" if fail else ""))
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
