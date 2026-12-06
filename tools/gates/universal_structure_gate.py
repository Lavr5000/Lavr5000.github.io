#!/usr/bin/env python
"""G-F2: the structure of the home page and the prices against the backend catalog (plan aivibes-universal-agents-2026-12-06).

    python tools/gates/universal_structure_gate.py [--back PATH/app.py | --catalog-json FILE]

 - exactly three products {setup-start, setup-max-agent, setup-vip} in the hero (#hero) and in the tariffs (#tarify);
 - every tariff card has one demo button [data-demo] of its own product;
 - the prices of the site (buttons data-amount and data-price-label, tiles, cards, comparison, meta, JSON-LD, the offer) equal
   the kopecks of SERVICE_CATALOG of the backend. Source of the catalog, in this order: --catalog-json (the answer of
   /api/services/catalog or {id: kopecks}); --back (webintake/app.py, read with ast: the file keeps SERVICE_CATALOG a pure literal);
   the sibling backend working copies; the contract of the stream (setup-start 2 500 000, setup-max-agent 3 000 000, setup-vip 4 500 000);
 - the closed position agrees with the site: `enabled=false` in the catalog <-> the product is in heldServices and its button reads «Записаться»;
 - no «скоро появится»; the support 5 000 ₽/month stands in the hero and in #support.
The offer is waiting for the owner (the gate does not ask to edit it): a price missing from oferta.html is a WARN, `--strict-oferta` makes it a failure.
Last line: G-F2 status=ok|fail checks=N failed=F warns=W catalog=<source>.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _site import ROOT, Served, block_metrika  # noqa: E402

PRODUCTS = ["setup-start", "setup-max-agent", "setup-vip"]
DEMO = {"setup-start": "start", "setup-max-agent": "max", "setup-vip": "vip"}
CONTRACT = {"setup-start": {"amount": 2500000, "enabled": True, "name": "Настройка помощника «Старт» на одном рабочем месте"},
            "setup-max-agent": {"amount": 3000000, "enabled": False, "name": "Настройка личного агента в MAX"},
            "setup-vip": {"amount": 4500000, "enabled": True, "name": "Настройка рабочего помощника VIP на компьютере и телефоне"}}
SUPPORT_KOP = 500000
BACK_GUESS = [ROOT.parent.parent / "ai-stroyka-orders-universal" / "webintake" / "app.py", ROOT.parent.parent / "ai-stroyka-orders" / "webintake" / "app.py"]


def rub(kop: int) -> str:
    return f"{kop // 100:,}".replace(",", " ") + " ₽"


def catalog_from_app(path: Path) -> dict | None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "SERVICE_CATALOG" for t in node.targets):
            raw = ast.literal_eval(node.value)
            return {k: {"amount": v["amount"], "enabled": v.get("enabled", True), "name": v["name"]} for k, v in raw.items()}
    return None


def load_catalog(args) -> tuple[dict, str]:
    if args.catalog_json:
        data = json.loads(Path(args.catalog_json).read_text(encoding="utf-8"))
        if isinstance(data, dict) and "services" in data:
            return {s["id"]: {"amount": s["amount"], "enabled": s.get("enabled", True), "name": s.get("name", "")} for s in data["services"]}, f"json:{args.catalog_json}"
        return {k: {"amount": v if isinstance(v, int) else v["amount"], "enabled": True, "name": ""} for k, v in data.items()}, f"json:{args.catalog_json}"
    for p in ([Path(args.back)] if args.back else BACK_GUESS):
        if p.is_file():
            cat = catalog_from_app(p)
            if cat and all(i in cat for i in PRODUCTS):
                return cat, f"back:{p.parent.parent.name}"
    return CONTRACT, "contract-fixture"


EXTRACT = r"""() => {
  const t = (n) => (n ? n.textContent.replace(/\s+/g, ' ').trim() : '');
  const pays = (root) => Array.from(root.querySelectorAll('a[data-pay]')).map(a => ({id: a.dataset.serviceId, amount: a.dataset.amount, label: a.dataset.priceLabel, order: a.dataset.order, text: t(a)}));
  const hero = document.querySelector('#hero');
  const tar = document.querySelector('#tarify');
  const sup = document.querySelector('#support');
  const cmp = Array.from(document.querySelectorAll('#compare table tbody tr')).map(tr => Array.from(tr.children).map(c => t(c)));
  const cmpHead = Array.from(document.querySelectorAll('#compare table thead th')).map(c => t(c));
  const metas = {};
  for (const m of document.querySelectorAll('meta[content]')) { const k = m.getAttribute('name') || m.getAttribute('property'); if (k) metas[k] = m.getAttribute('content'); }
  return {
    heroProducts: Array.from(hero.querySelectorAll('[data-product]')).map(e => e.dataset.product),
    heroPay: pays(hero),
    heroTilePrices: Array.from(hero.querySelectorAll('[data-product]')).map(e => ({id: e.dataset.product, price: t(e.querySelector('.h4-tile-price'))})),
    cards: Array.from(tar.querySelectorAll('article[data-tariff]')).map(a => ({
      id: a.dataset.tariff, product: a.dataset.product, price: t(a.querySelector('.tariff-price')),
      demos: Array.from(a.querySelectorAll('button[data-demo]')).map(b => b.dataset.demo), pay: pays(a)})),
    heroText: t(hero), supportText: t(sup), body: t(document.body.cloneNode(true)),
    supportBtn: sup ? Array.from(sup.querySelectorAll('a[data-request]')).map(a => ({id: a.dataset.serviceId, label: a.dataset.priceLabel})) : [],
    cmp, cmpHead, metas,
    ld: Array.from(document.querySelectorAll('script[type="application/ld+json"]')).map(s => s.textContent),
    config: {held: (window.AI_PAY || {}).heldServices || []}
  };
}"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--back")
    ap.add_argument("--catalog-json")
    ap.add_argument("--strict-oferta", action="store_true")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    root = Path(args.root)
    cat, source = load_catalog(args)

    from playwright.sync_api import sync_playwright
    with Served(root) as base, sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1440, "height": 900})
        block_metrika(pg)
        pg.goto(base + "/", wait_until="load")
        d = pg.evaluate(EXTRACT)
        br.close()

    checks: list[tuple[str, bool, str, bool]] = []   # (name, ok, detail, is_warn)

    def chk(name: str, ok: bool, detail: str = "", warn: bool = False):
        checks.append((name, bool(ok), detail, warn))

    want = sorted(PRODUCTS)
    chk("catalog has the three products", all(i in cat for i in PRODUCTS), source)
    chk("hero: exactly three products", sorted(d["heroProducts"]) == want, str(d["heroProducts"]))
    chk("hero: a buy/sign button for each", sorted(p["id"] for p in d["heroPay"]) == want, str([p["id"] for p in d["heroPay"]]))
    chk("#tarify: exactly three tariff cards", sorted(c["id"] for c in d["cards"]) == want and len(d["cards"]) == 3, str([c["id"] for c in d["cards"]]))
    for c in d["cards"]:
        chk(f"card {c['id']}: one demo button of its own", c["demos"] == [DEMO.get(c["id"])], str(c["demos"]))
        chk(f"card {c['id']}: data-product = data-tariff", c["product"] == c["id"], str(c["product"]))
    for p in PRODUCTS:
        if p not in cat:
            continue
        kop, name = cat[p]["amount"], cat[p].get("name", "")
        for where, pays in (("hero", d["heroPay"]), ("card", [x for c in d["cards"] for x in c["pay"]])):
            for b in [x for x in pays if x["id"] == p]:
                chk(f"{p} {where} button: data-amount = catalog {kop}", b["amount"] == str(kop), b["amount"])
                chk(f"{p} {where} button: label = {rub(kop)}", b["label"] == rub(kop), b["label"])
                if name:
                    chk(f"{p} {where} button: data-order = catalog name", b["order"] == name, b["order"])
        tile = [t for t in d["heroTilePrices"] if t["id"] == p]
        chk(f"{p} hero tile price = {rub(kop)}", bool(tile) and tile[0]["price"] == rub(kop), str(tile))
        card = [c for c in d["cards"] if c["id"] == p]
        chk(f"{p} card price = {rub(kop)}", bool(card) and card[0]["price"] == rub(kop), str(card[0]["price"] if card else None))
    # the comparison: the row «Цена настройки» in the order of the columns
    row = next((r for r in d["cmp"] if r and r[0].startswith("Цена")), None)
    chk("comparison: 3 product columns", len(d["cmpHead"]) == 4, str(d["cmpHead"]))
    chk("comparison: prices of the row = catalog", row is not None and row[1:4] == [rub(cat[p]["amount"]) for p in PRODUCTS if p in cat], str(row))
    # meta and JSON-LD
    exp = {rub(cat[p]["amount"]) for p in PRODUCTS if p in cat} | {rub(SUPPORT_KOP)}
    for k in ("description", "og:description", "twitter:description"):
        found = set(re.findall(r"\d[\d ]*\d ₽|\d ₽", d["metas"].get(k, "")))
        chk(f"meta {k}: prices ⊆ catalog", found <= exp and bool(found), str(sorted(found)))
    svc = []
    for blob in d["ld"]:
        for n in json.loads(blob).get("@graph", []):
            if n.get("@type") == "Service":
                svc.append((n["name"], n["offers"]["price"]))
    chk("JSON-LD: a Service per product with the catalog price", sorted(p for _, p in svc) == sorted(str(cat[i]["amount"] // 100) for i in PRODUCTS if i in cat), str(svc))
    # the retired promise, the support
    chk("no «скоро появится»", not re.search(r"скоро появит|скоро запуск", d["body"], re.I))
    chk("support 5 000 ₽/month in the hero", "Сопровождение" in d["heroText"] and rub(SUPPORT_KOP) in d["heroText"], "")
    chk("support 5 000 ₽/month in #support", rub(SUPPORT_KOP) in d["supportText"] and any(b["label"] == rub(SUPPORT_KOP) for b in d["supportBtn"]), str(d["supportBtn"]))
    # the closed position
    for p in PRODUCTS:
        if p in cat and not cat[p]["enabled"]:
            btns = [b for b in d["heroPay"] + [x for c in d["cards"] for x in c["pay"]] if b["id"] == p]
            chk(f"{p}: closed in the catalog -> held on the site", p in d["config"]["held"], str(d["config"]["held"]))
            chk(f"{p}: closed -> every button reads «Записаться»", bool(btns) and all(b["text"] == "Записаться" for b in btns), str([b["text"] for b in btns]))
        elif p in cat:
            chk(f"{p}: open in the catalog -> not held on the site (vip stays a request by its own ban)", p == "setup-vip" or p not in d["config"]["held"], str(d["config"]["held"]))
    # the offer waits for the owner: a missing price is a warning
    oferta = re.sub(r"\s+", " ", (root / "oferta.html").read_text(encoding="utf-8"))
    for p in PRODUCTS + ["support"]:
        r = rub(cat[p]["amount"]) if p in cat else rub(SUPPORT_KOP)
        chk(f"oferta.html carries {r} ({p})", r in oferta, "the offer waits for the owner" if r not in oferta else "", warn=not args.strict_oferta)

    failed = [c for c in checks if not c[1] and not c[3]]
    warns = [c for c in checks if not c[1] and c[3]]
    for n, ok, det, w in checks:
        if not ok:
            print(f"{'WARN' if w else 'FAIL'} {n} {det}")
    print(f"G-F2 status={'ok' if not failed else 'fail'} checks={len(checks)} passed={sum(1 for c in checks if c[1])} failed={len(failed)} warns={len(warns)} catalog={source}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
