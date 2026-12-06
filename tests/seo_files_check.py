#!/usr/bin/env python
"""SEO files gate: robots.txt, sitemap.xml, llms.txt and the JSON-LD blocks agree with the pages.

    python tests/seo_files_check.py [--root DIR]

Offline, stdlib only. Checks over the repository (or DIR):
  a. `scripts/build_seo_files.py --check` passes - the committed files are what the generator writes;
  b. sitemap.xml is valid XML and lists exactly the self-canonical pages without noindex;
  c. robots.txt, read by RFC 9309 (longest match wins, Allow wins a tie), leaves every sitemap path
     and the stylesheets /assets/site2.css, /assets/site3.css, /assets/chrome.css open for *, Googlebot,
     YandexBot, GPTBot, ClaudeBot, PerplexityBot, and names the sitemap;
  d. every price in roubles, every label and every explanation of llms.txt is found word for word
     in the pages;
  e. index.html carries exactly one generated JSON-LD block, the JSON parses; it has WebSite + Organization +
     no Person (the site speaks as the seller, IE Lavrova; universal-agents F1) and exactly one Service/Offer per tariff `a[data-pay]`
     inside a tariff card (name = data-order, price = digits of data-price-label, url = /#<id of the card>:
     #service-5, #vip, #service-rieltor - at least 3). IA step: the tariffs moved from /services/ to the home page;
     services/index.html and about.html are redirect pages: canonical of the home page, no noindex, listed in
     neither sitemap.xml nor llms.txt; /rieltor/ is indexable (no noindex) and listed in both;
  f. the published files carry no archived service (services.js `archived: true`), no Hermes, no "15 000 ₽",
     no #pokaz, and /spasibo/ (noindex) is in neither sitemap.xml nor llms.txt;
  g. the two generators do not fight: on a scratch copy of the tree, seo -> chrome -> seo and
     chrome -> seo -> chrome leave every page and generated file byte-identical (compared as LF text) to
     the starting state, which must itself be the fixed point.
Built-in negative probes (each one must be caught): `Disallow: /`; `Allow: /` + `Disallow: /rieltor/`;
a price that is on no page; a trailing comma in the JSON; a Service with a wrong Offer price; a Hermes line
with 15 000 in llms.txt.
Last line: SEO_FILES_CHECK status=<ok|fail> pages=<n> neg=<caught>/6
"""
from __future__ import annotations

import hashlib
import html as htmllib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

SITE = "https://ai-vibes.ru"
SKIP_DIRS = {".git", "node_modules", "tests", "docs", "idm", "scripts", "out", ".next"}
AGENTS = ["*", "Googlebot", "YandexBot", "GPTBot", "ClaudeBot", "PerplexityBot"]
EXTRA_PATHS = ["/assets/site2.css", "/assets/site3.css", "/assets/chrome.css"]
LD_PAGES = ["index.html"]  # the tariffs and the JSON-LD live on the home page since the IA step
REDIRECT_PAGES = ["services/index.html", "about.html"]  # static redirect pages: out of sitemap.xml and llms.txt
MIN_TARIFFS = 2  # #service-5, #vip (realtor card removed, PO 2026-11-15 R-1-V)
BEGIN = "<!-- seo:jsonld:begin (scripts/build_seo_files.py) -->"
END = "<!-- seo:jsonld:end -->"
FORBIDDEN_TEXT = ["Hermes", "15 000", "#pokaz", "Покажу агента"]  # replaced offers: must not reach generated files
LD_SCRIPT = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)
FORBIDDEN_KEYS = {"jobTitle", "worksFor", "legalName", "taxID", "vatID", "telephone", "address", "birthDate"}
PRICE = re.compile(r"(?:от )?\d[\d ]*\d ₽|\d ₽")
SM_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def norm(s: str) -> str:
    s = htmllib.unescape(s or "").replace(" ", " ").replace(" ", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip()


class Page(HTMLParser):
    """Visible text plus attribute values of one page; script and style bodies are skipped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.attrs, self.canonical, self.noindex, self._skip = [], [], None, False, 0

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in ("script", "style", "noscript", "template"):
            self._skip += 1
            return
        if tag == "meta" and (a.get("name") or "").lower() == "robots" and "noindex" in a.get("content", "").lower():
            self.noindex = True
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical = a.get("href")
        self.attrs.extend(norm(v) for v in a.values() if v)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "template"):
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def load_pages(root: Path) -> dict[str, Page]:
    out = {}
    for f in sorted(root.rglob("*.html")):
        rel = f.relative_to(root).as_posix()
        if set(rel.split("/")[:-1]) & SKIP_DIRS:
            continue
        p = Page()
        p.feed(read(f))
        p.close()
        out[rel] = p
    return out


def loc_of(rel: str) -> str:
    return SITE + "/" + (rel[: -len("index.html")] if rel.endswith("index.html") else rel)


def expected_locs(pages: dict[str, Page]) -> set[str]:
    return {loc_of(rel) for rel, p in pages.items() if p.canonical == loc_of(rel) and not p.noindex}


# --- b. sitemap ---------------------------------------------------------------------------------
def check_sitemap(xml_text: str, expected: set[str]) -> list[str]:
    try:
        tree = ET.fromstring(xml_text.encode("utf-8"))
    except ET.ParseError as e:
        return [f"sitemap.xml is not valid XML: {e}"]
    locs = [(el.text or "").strip() for el in tree.iter(SM_NS + "loc")]
    bad = []
    if len(locs) != len(set(locs)):
        bad.append("sitemap.xml lists a page twice")
    if set(locs) - expected:
        bad.append(f"in sitemap.xml but not a self-canonical page: {sorted(set(locs) - expected)}")
    if expected - set(locs):
        bad.append(f"self-canonical page missing from sitemap.xml: {sorted(expected - set(locs))}")
    return bad


# --- c. robots (RFC 9309) -----------------------------------------------------------------------
def parse_robots(text: str) -> tuple[list[tuple[list[str], list[tuple[str, str]]]], list[str]]:
    groups, sitemaps, agents, rules, in_rules = [], [], [], [], False
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (x.strip() for x in line.split(":", 1))
        key = key.lower()
        if key == "sitemap":
            sitemaps.append(value)
        elif key == "user-agent":
            if in_rules:
                groups.append((agents, rules))
                agents, rules, in_rules = [], [], False
            agents.append(value.lower())
        elif key in ("allow", "disallow") and agents:
            in_rules = True
            if value:
                rules.append((key, value))
    if agents:
        groups.append((agents, rules))
    return groups, sitemaps


def _rule_matches(pattern: str, path: str) -> bool:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    rx = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
    return re.match(rx + ("$" if anchored else ""), path) is not None


def robots_allows(text: str, agent: str, path: str) -> bool:
    groups, _ = parse_robots(text)
    own = [r for names, rs in groups if agent.lower() in names for r in rs]
    star = [r for names, rs in groups if "*" in names for r in rs]
    named = any(agent.lower() in names for names, _ in groups)
    best_len, best_allow = -1, True
    for kind, pattern in (own if named else star):
        if _rule_matches(pattern, path):
            if len(pattern) > best_len or (len(pattern) == best_len and kind == "allow"):
                best_len, best_allow = len(pattern), kind == "allow"
    return best_allow


def check_robots(text: str, paths: list[str]) -> list[str]:
    bad = [f"robots.txt closes {path} for {agent}"
           for agent in AGENTS for path in paths if not robots_allows(text, agent, path)]
    if f"{SITE}/sitemap.xml" not in parse_robots(text)[1]:
        bad.append("robots.txt has no Sitemap line for the site map")
    return bad


# --- d. llms.txt --------------------------------------------------------------------------------
def has_price(corpus: str, price: str) -> bool:
    return re.search(r"(?<!\d)(?<!\d )" + re.escape(price), corpus) is not None


def check_llms(text: str, pages: dict[str, Page]) -> list[str]:
    visible = norm(" ".join(norm("".join(p.text)) for p in pages.values()))
    values = {v for p in pages.values() for v in p.attrs}
    bad = []

    def found(fragment: str) -> bool:
        fragment = norm(fragment)
        return not fragment or fragment in visible or fragment in values

    for price in PRICE.findall(text):
        if not has_price(visible + " " + " ".join(sorted(values)), norm(price)):
            bad.append(f"llms.txt price is on no page: {price!r}")
    for line in text.splitlines():
        if line.startswith("## ") or not line.strip():
            continue
        if line.startswith("# "):
            parts = [line[2:]]
        elif line.startswith("> "):
            parts = [line[2:]]
        else:
            m = re.fullmatch(r"- \[(.+?)\]\((\S+?)\)(?:: (.*))?", line)
            if not m:
                bad.append(f"llms.txt line of unknown shape: {line[:60]!r}")
                continue
            label, url, detail = m.group(1), m.group(2), m.group(3) or ""
            parts = [label] + detail.split(" · ")
            if not (url.startswith(SITE + "/") or url in values):
                bad.append(f"llms.txt link is on no page: {url}")
        for part in parts:
            if not found(part):
                bad.append(f"llms.txt text is on no page: {norm(part)[:70]!r}")
    return bad


# --- e. JSON-LD ---------------------------------------------------------------------------------
def _keys(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k
            yield from _keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from _keys(v)


def expected_tariffs(raw: str) -> list[tuple[str, str, str]]:
    """(data-order, price digits, url) for every `a[data-pay]` inside a tariff card of the home page, url from the card's own id."""
    out = []
    for art in re.finditer(r"<article\b([^>]*)>(.*?)</article>", raw, re.S):
        cid = re.search(r'\bid="([^"]+)"', art.group(1))
        for tag in re.findall(r"<a\b[^>]*\bdata-pay\b[^>]*>", art.group(2)):
            order = re.search(r'\bdata-order="([^"]*)"', tag)
            label = re.search(r'\bdata-price-label="([^"]*)"', tag)
            if order and label and cid:
                out.append((norm(order.group(1)), re.sub(r"\D", "", label.group(1)), f"{SITE}/#{cid.group(1)}"))
    return out


def check_jsonld(rel: str, raw: str) -> list[str]:
    bad = []
    if raw.count(BEGIN) != 1 or raw.count(END) != 1:
        return [f"{rel}: expected exactly one generated JSON-LD block, markers {raw.count(BEGIN)}/{raw.count(END)}"]
    block = raw[raw.index(BEGIN): raw.index(END)]
    scripts = LD_SCRIPT.findall(raw)
    if len(scripts) != 1 or scripts[0] not in block:
        return [f"{rel}: expected one ld+json script inside the markers, found {len(scripts)}"]
    eol = "\r\n" if "\r\n" in raw.replace(block, "") else "\n"
    if eol == "\n" and "\r" in block or eol == "\r\n" and re.search(r"(?<!\r)\n", block):
        bad.append(f"{rel}: the JSON-LD block does not keep the line endings of the file")
    try:
        data = json.loads(scripts[0])
    except ValueError as e:
        return bad + [f"{rel}: JSON-LD does not parse: {e}"]
    extra = FORBIDDEN_KEYS & set(_keys(data))
    if extra:
        bad.append(f"{rel}: JSON-LD carries fields that must not be published: {sorted(extra)}")
    graph = data.get("@graph", [])
    types = [n.get("@type") for n in graph]
    if rel == "index.html":
        if sorted(t for t in types if t != "Service") != ["Organization", "WebSite"]:
            bad.append(f"{rel}: expected WebSite and Organization besides the Services (no Person); got {types}")
        for n in graph:
            if n.get("@type") == "Organization" and "ИП Лаврова" not in str(n.get("description", "")):
                bad.append(f"{rel}: Organization.description must name the seller (ИП Лаврова), got {n.get('description')!r}")
        want = expected_tariffs(raw)
        got = [(n.get("name"), (n.get("offers") or {}).get("price"), n.get("url"))
               for n in graph if n.get("@type") == "Service"]
        if sorted(got) != sorted(want):
            bad.append(f"{rel}: Services {got} differ from the a[data-pay] tariffs {want}")
        if len(want) < MIN_TARIFFS:
            bad.append(f"{rel}: {len(want)} a[data-pay] tariff cards found, expected >= {MIN_TARIFFS} (#service-5, #vip)")
        for n in graph:
            if n.get("@type") == "Service":
                o = n.get("offers") or {}
                if o.get("@type") != "Offer" or o.get("priceCurrency") != "RUB" or o.get("url") != n.get("url"):
                    bad.append(f"{rel}: Service {n.get('url')} has no proper Offer (RUB, same url)")
    return bad


# --- f. nothing archived or replaced in the published files ---------------------------------------
def archived_titles(root: Path) -> list[str]:
    f = root / "services.js"
    if not f.exists():
        return []
    out = []
    for rec in re.split(r"\n  \{", read(f)):
        if re.search(r"\barchived:\s*true\b", rec):
            m = re.search(r'title:\s*\{\s*ru:\s*"([^"]+)"', rec)
            if m:
                out.append(m.group(1))
    return out


def check_forbidden(name: str, text: str, titles: list[str]) -> list[str]:
    return [f"{name} contains {w!r}" for w in FORBIDDEN_TEXT + titles if w in text]


def check_ia_pages(pages: dict[str, Page], sitemap: str, llms: str) -> list[str]:
    """IA step: redirect pages are out of the SEO files and carry the home canonical without noindex;
    /rieltor/ is indexable and listed in sitemap.xml and llms.txt."""
    bad = []
    for rel in REDIRECT_PAGES:
        p = pages.get(rel)
        if p is None:
            bad.append(f"{rel}: redirect page is missing")
            continue
        if p.canonical != SITE + "/":
            bad.append(f"{rel}: canonical must be {SITE}/, got {p.canonical!r}")
        if p.noindex:
            bad.append(f"{rel}: redirect page must not carry noindex")
        url = loc_of(rel)
        stem = url[: -len("index.html")] if url.endswith("index.html") else url
        for name, text in (("sitemap.xml", sitemap), ("llms.txt", llms)):
            if stem in text or url in text:
                bad.append(f"{name} lists the redirect page {stem}")
    r = pages.get("rieltor/index.html")
    if r is None:
        bad.append("rieltor/index.html is missing")
    else:
        if r.noindex:
            bad.append("/rieltor/ must be indexable: noindex is still there")
        if r.canonical != SITE + "/rieltor/":
            bad.append(f"/rieltor/ canonical must be {SITE}/rieltor/, got {r.canonical!r}")
    for name, text in (("sitemap.xml", sitemap), ("llms.txt", llms)):
        if SITE + "/rieltor/" not in text:
            bad.append(f"{name} does not list {SITE}/rieltor/")
    return bad


def check_spasibo(sitemap: str, llms: str) -> list[str]:
    return [f"{n} lists /spasibo/ (noindex page)" for n, t in (("sitemap.xml", sitemap), ("llms.txt", llms))
            if "/spasibo" in t]


# --- g. the generators are a fixed point in any order ---------------------------------------------
def _lf_digest(root: Path) -> dict[str, str]:
    out = {}
    for f in sorted(root.rglob("*")):
        rel = f.relative_to(root).as_posix()
        if f.is_file() and f.suffix in (".html", ".txt", ".xml") and not set(rel.split("/")[:-1]) & SKIP_DIRS:
            text = f.read_bytes().decode("utf-8").replace("\r\n", "\n")
            out[rel] = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    return out


def check_generators_commute(root: Path, here: Path) -> list[str]:
    seo, chrome = here / "scripts" / "build_seo_files.py", here / "scripts" / "build_chrome.py"
    if not chrome.exists():
        return ["scripts/build_chrome.py is missing, cannot prove the generators commute"]
    ignore = shutil.ignore_patterns(".git", "node_modules", "idm", "docs", "tests", "out", ".next")
    steps = {"S": lambda w: [sys.executable, str(w / "scripts" / "build_seo_files.py"), "--root", str(w), "--write"],
             "C": lambda w: [sys.executable, str(w / "scripts" / "build_chrome.py"), "--write"]}
    bad = []
    with tempfile.TemporaryDirectory(prefix="seo-commute-") as tmp:
        for order in ("SCS", "CSC"):
            work = Path(tmp) / order
            shutil.copytree(root, work, ignore=ignore)
            (work / "scripts").mkdir(exist_ok=True)
            shutil.copy2(seo, work / "scripts" / "build_seo_files.py")
            shutil.copy2(chrome, work / "scripts" / "build_chrome.py")
            start = _lf_digest(work)
            for step in order:
                r = subprocess.run(steps[step](work), capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", cwd=str(work))
                if r.returncode != 0:
                    bad.append(f"generators {order}: step {step} failed: {(r.stdout.strip().splitlines() or ['no output'])[-1]}")
                    break
            else:
                end = _lf_digest(work)
                moved = sorted(k for k in set(start) | set(end) if start.get(k) != end.get(k))
                if moved:
                    bad.append(f"generators {order} change the tree: {moved[:6]}")
    return bad


# --- run ----------------------------------------------------------------------------------------
def negative_probes(robots: str, llms: str, pages: dict[str, Page], paths: list[str], svc_raw: str) -> int:
    caught = 0
    caught += bool(check_robots("User-agent: *\nDisallow: /\n\nSitemap: %s/sitemap.xml\n" % SITE, paths))
    caught += bool(check_robots("User-agent: *\nAllow: /\nDisallow: /rieltor/\n\nSitemap: %s/sitemap.xml\n" % SITE, paths))
    first = PRICE.search(llms)
    probe = llms.replace(first.group(0), "1 500 ₽", 1) if first else llms + "- [x](%s/): 1 500 ₽\n" % SITE
    caught += bool(check_llms(probe, pages))
    caught += bool(check_jsonld("index.html", svc_raw.replace("}</script>", ",}</script>", 1)))
    caught += bool(check_jsonld("index.html", svc_raw.replace('"price":"25000"', '"price":"24900"', 1)))
    caught += bool(check_forbidden("llms.txt", llms + "- [Hermes Agent](%s/#service-5): 15 000 ₽\n" % SITE, []))
    return caught


def main() -> int:
    root = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[1]
    here = Path(__file__).resolve().parents[1]
    bad = []
    gen = subprocess.run([sys.executable, str(here / "scripts" / "build_seo_files.py"), "--root", str(root), "--check"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    if gen.returncode != 0:
        bad.append("generator --check: " + (gen.stdout.strip().splitlines() or ["no output"])[-1])
    pages = load_pages(root)
    expected = expected_locs(pages)
    paths = sorted(loc[len(SITE):] for loc in expected) + EXTRA_PATHS
    try:
        robots, sitemap, llms = read(root / "robots.txt"), read(root / "sitemap.xml"), read(root / "llms.txt")
    except FileNotFoundError as e:
        print(f"FAIL missing file: {e.filename}")
        print(f"SEO_FILES_CHECK status=fail pages={len(expected)} neg=0/6")
        return 1
    bad += check_sitemap(sitemap, expected)
    bad += check_robots(robots, paths)
    bad += check_llms(llms, pages)
    raws = {rel: read(root / rel) for rel in LD_PAGES}
    for rel, raw in raws.items():
        bad += check_jsonld(rel, raw)
    titles = archived_titles(root)
    for name, text in (("llms.txt", llms), ("sitemap.xml", sitemap), ("robots.txt", robots)):
        bad += check_forbidden(name, text, titles)
    for rel, raw in raws.items():
        block = raw[raw.find(BEGIN): raw.find(END)]
        bad += check_forbidden(rel + " (JSON-LD)", block, titles)
    bad += check_spasibo(sitemap, llms)
    bad += check_ia_pages(pages, sitemap, llms)
    bad += check_generators_commute(root, here)
    neg = negative_probes(robots, llms, pages, paths, raws["index.html"])
    for line in bad:
        print("FAIL " + line)
    ok = not bad and neg == 6
    print(f"SEO_FILES_CHECK status={'ok' if ok else 'fail'} pages={len(expected)} neg={neg}/6")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
