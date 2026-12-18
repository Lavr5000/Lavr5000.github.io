#!/usr/bin/env python
"""Gate S of the sections «Продажа» / «Аренда» on /rieltor/ (TZ-2026-12-02-rieltor-sections, section 4: S1-S14).

    python tests/rieltor_sections_check.py --static        # S14 only: byte compare with BASE_SHA, no browser (allowed at night)
    python tests/rieltor_sections_check.py                 # the release (working tree): S1-S14, Chromium + WebKit
    python tests/rieltor_sections_check.py --base          # the red run: RED_BASE_SHA (the page before the sections) served as the release
    python tests/rieltor_sections_check.py --mutants       # the release (Chromium) once, then every mutant (Chromium)
    python tests/rieltor_sections_check.py --debug --mutant M04   # one mutant (NOT acceptance)
    options: --repeat N (S5 and S6 N times in a row, printed in the last line), --mutants-webkit (mutants with WebKit);
    --debug (NOT ACCEPTANCE: allows served files that differ from HEAD^{tree}, --only S5,S6, --chromium-only and
             --mutant; prints «DEBUG RUN», scope=debug, and never exits 0: a pass is code 3)

Exit codes: 0 - acceptance: every S1-S14 ran on the committed tree and passed; 1 - a check failed (the ids are printed);
2 - the environment or the test itself is broken (outside the day window - checked before every browser set and every
mutant, NIGHT_*, no WebKit, the network control failed, a served file differs from HEAD^{tree} without --debug, a full
run that did not execute every check, a working API address left in a served file, a mutant replacement not found
exactly once, a mutant red/green set differs from the recorded one, a stray page error in a mutant run, the red run on
RED_BASE_SHA without the expected red set); 3 - a --debug run passed (not acceptance). Code 2 proves neither success nor red.

Two commits. BASE_SHA (1fd75af) is the page with the sections as deployed (live since 2026-12-02 21:16): the reference of
the order call (S8, S13) and of the byte compare (S14). RED_BASE_SHA (9002fc1) is the page before the sections: the red
run --base serves it as the release (S1-S5 red, S14 green: the served set is its own reference), and it gives the «old»
HTML, JS and CSS of the S12 mixes (a visitor's cache of the page before 2026-12-02).

Protection (TZ «Защита теста S»):
  * without RIELTOR_SECTIONS_DAY=1, with any NIGHT_* variable or outside 08:00-20:00 local time: code 2 before Playwright
    is imported; --static (S14) works at any time;
  * the test serves every file itself (a local threaded server, files kept in memory): BASE_SHA is read with
    `git show 1fd75af:<path>`, RED_BASE_SHA with `git show 9002fc1:<path>` (a worktree file is reused only when its git
    blob hash equals the blob of that commit), the release is the working tree. In every served text
    `https://api.ai-vibes.ru` is replaced by the trap server; every body of every set (BASE, RED_BASE, release, the
    S7/S9/S11/S13 variants, the 8 S12 mixes, every mutant) is built and checked before a browser starts: a remaining
    `api.ai-vibes.ru` is code 2. The page CSP (meta) therefore names the trap address too;
  * the trap listens on a free port outside the Fetch Standard bad-port list, logs every request (preflight included)
    and answers 503;
  * the browsers start with the proxy 127.0.0.1:9 (closed); the own server and the trap listen on 127.0.0.2, the canary
    on 127.0.0.1; the bypass entries are 127.0.0.2:<own server> and 127.0.0.2:<trap> in Chromium and the host 127.0.0.2
    in WebKit (its Windows network stack ignores a port in a bypass entry), set for Chromium and WebKit separately (Playwright forces `<-loopback>` in Chromium, so loopback goes to the proxy
    too); service workers are blocked; there is no `route` at all;
  * before the scenarios, in each launched browser and with no route handlers: http://blocked.invalid/ through the dead
    proxy must fail, a canary server on another loopback port must not be reached (only the two bypass entries go
    direct), a deliberate request to the trap must be logged by the trap, the own server must answer, and the request
    log of the context must see all of them - otherwise code 2;
  * every request of every scenario context is logged; a request that does not go to the own server fails the check
    (the trap must have zero hits in the scenarios; S8 replaces `fetch` inside the page, so no request is made).

Checks (ids printed as `  ok   S<n>` / `  FAIL S<n>: <reason>`):
  S1  at scrollY=0 both areas are fully visible under the header at 360x640, 375x553, 390x664, 390x800, 1440x900:
      elementFromPoint at the centre and 3 px inside the four corners hits the link or its child; «Продажа» first.
      Chromium and WebKit.
  S2  the area texts equal the fixed strings; «скоро» matches the catalog: while the «Аренда» text says «скоро», the
      catalog must close arenda and yurproverka-arenda; invest-podbor and the sale services are open.
  S3  the catalog sha256 is 3c84ebf28499... (another hash: fail until the references are updated); the grid sequence
      equals the recorded one; section headings h2, card titles h3; ids unique; no unknown service; data-build=ok;
      every card exactly once; the headings carry the ids prodazha/arenda with tabindex=-1, the static anchors are gone.
  S4  «Аренда» holds exactly yurproverka-arenda, arenda, stavka-arendy and invest-podbor (in this order; the «скоро» stub ends the
      section only in a catalog without yurproverka-arenda, see S9), the stub title is right; a «скоро» card has no
      link, no button and no «₽» (the stub also no term).
  S5  click and Enter at 1440 and 390, Chromium and WebKit: the right address, the heading under the header and inside
      the viewport, the next Tab lands inside the section; «Продажа» then «Аренда», back and forward restore address
      and place.
  S6  direct open of #prodazha, #arenda, #uslugi (Chromium and WebKit) shows the place; with fonts and scene frames
      delayed by 1 s the section is visible after load; a reload after a manual scroll stays where it was (WebKit: or the
      browser's own fragment place, as on RED_BASE_SHA, and never a page scroll call); leaving to a
      local page and back restores the place: Chromium without bfcache (pageshow.persisted === false) and with bfcache
      (`--disable-back-forward-cache` removed via ignore_default_args, persisted === true); WebKit: when the first
      return gives persisted === true (bfcache available) a second return with the cache switched off for the page
      (HTML with Cache-Control: no-store and an unload handler) must give persisted === false, both restore the place;
      otherwise `S6.webkit_bfcache=not_verified` and the place is checked anyway.
  S7  JS off, catalog 404, a syntax error, an empty catalog, a broken entry in the middle: data-build=fallback, ids
      unique, the static list with the bot links of the open services, both area links lead to the start of the list.
  S8  for every open service, on BASE_SHA and on the release: an empty e-mail gives the old error and no call; a filled
      form with `fetch` replaced in the page gives one call whose address, method, headers and body equal BASE_SHA
      (except the random UUID), the id in the body is the card id, the card price is the catalog price; the same with a
      promo code.
  S9  fixed catalogs: shuffled order, yurproverka-arenda open and closed (one card, no stub) and removed from the
      catalog (the «скоро» stub ends «Аренда»: bare, no link, button or price), open subscription and bundle, an unknown
      service (in «Другие услуги»), an empty section (no heading).
  S10 320/360/390/767/768/900/901/1440: no horizontal overflow, no page error, no CSP violation, no foreign request;
      one column up to 767, two above; areas >= 88 px high; section headings span the grid.
  S11 for every closed id (and the stub id while the catalog does not open yurproverka-arenda): ?service=, ?start=usl-,
      #usl-, #<id> open no form and add no link, button or price to the closed card.
  S12 all 8 mixes of old/new HTML, JS and CSS (old = RED_BASE_SHA, new = the release): the cards are there, the form
      opens, no errors; area links (if any) lead to the section or to the start of the list (place only).
  S13 faults inserted into the served rieltor.js: in the plan and in a heading - flat, all cards, S8 equal to BASE; in
      the id transfer and in the scroll - the cards and S8; in build() - fallback; the console carries the reason code.
  S14 rieltor.js up to the line `var frag;`, uslugi.catalog.js, the USLUGI block and spasibo/index.html are byte-equal
      to BASE_SHA; assets/spasibo.js has exactly one of two bodies - byte-equal to BASE_SHA, or the git blob of ea55966
      (the fallback bind code of a service order, DKP p. 1, 03.12); any other change is a fail (no browser).
Every report prints the tree hash of the release (HEAD^{tree} and the sha256 of the served working set), both base
commits and the sha256 of this test file. Last line: RIELTOR-SECTIONS status=ok|fail|debug-pass|debug-fail ... scope
repeat ... failed=<ids>.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# BASE_SHA: the page with the sections as deployed (live since 2026-12-02 21:16) - the reference of the order call (S8,
# S13) and of the byte compare (S14). RED_BASE_SHA: the page before the sections - served as the release by the red run
# --base (S1-S5 red, S14 green) and the «old» HTML, JS and CSS of the S12 mixes.
BASE_SHA = "1fd75af22664f505712154acf0d2f6fc0d096d8e"
BASE_REF = "1fd75af"
RED_BASE_SHA = "9002fc199c36a7c2dcaf34b3c522278c979d0c69"
RED_BASE_REF = "9002fc1"
API = "https://api.ai-vibes.ru"
API_HOST = "api.ai-vibes.ru"
PAGE = "/rieltor/"
BOT = "https://max.ru/id644404692540_3_bot?start="
# the `sha256` field of the catalog JSON (the same value as data-uslugi-sha256 of the static list; not the hash of the
# file): uslugi.catalog.js of 1fd75af; ea55966 did not change the catalog
CATALOG_SHA = "31e107e49b738333f258c6682b976c1b5c235f0c1f2a4e3af1b02327a63570c3"
NB = " "
CHECKS = [f"S{i}" for i in range(1, 15)]
BROWSER_CHECKS = set(CHECKS) - {"S14"}
DAY_FROM, DAY_TO = 8, 20

AREAS = [("prodazha", "Продажа", "Справка о цене, проверка, фото, договоры"),
         ("arenda", "Аренда", "Договор, проверка, инвестподбор")]
SALE = ["spravka-cena", "yurproverka", "foto-plan", "dkp", "predv-dkp"]
RENT = ["arenda", "invest-podbor", "yurproverka-arenda", "stavka-arendy"]
STUB_ID = "yurproverka-arenda"
STUB_TITLE = "Юридическая проверка перед арендой"
SECTION_KEYS = ["prodazha", "arenda", "drugie"]
# The reference of S3 for the catalog with the sha256 CATALOG_SHA: (child kind, key) of the direct children of
# #uslugi-tiles on the deployed page 1fd75af, written as literal rows (not computed from the catalog being checked).
# «Аренда» keeps the order of the catalog: yurproverka-arenda (the 3rd service), arenda, invest-podbor; the stub is
# not built while the catalog has the service (it is checked in S9). Update only together with a checked catalog update.
S3_GRID = [("h", "prodazha"), ("card", "spravka-cena"), ("card", "yurproverka"), ("card", "foto-plan"),
           ("card", "dkp"), ("card", "predv-dkp"), ("h", "arenda"), ("card", "yurproverka-arenda"),
           ("card", "arenda"), ("card", "invest-podbor"), ("h", "drugie"), ("card", "paket-5"),
           ("card", "kontent-socseti"), ("card", "razmeshchenie"), ("card", "podbor-banka"),
           ("card", "setup-rieltor")]
S3_IDS = [k for t, k in S3_GRID if t == "card"]
S9_VARIANTS = ["s9-shuffled", "s9-yra-on", "s9-yra-off", "s9-yra-out", "s9-open-sub-bundle", "s9-unknown", "s9-empty-section"]
S1_VIEWPORTS = [(360, 640), (375, 553), (390, 664), (390, 800), (1440, 900)]
S10_WIDTHS = [320, 360, 390, 767, 768, 900, 901, 1440]
PLACE_SLACK = 40      # a heading «at its place»: its top between the header bottom and header bottom + 40 px (scroll-padding 80)
Y_SLACK = 10          # a restored scroll position may differ by this many px
SERVE_EXCLUDE = re.compile(r"^(?:tests|scripts|deploy|tools|catalog|node_modules)/|(?:^|/)\.|\.(?:py|md|pyc)$")
TEXT_EXT = {".html", ".htm", ".js", ".mjs", ".css", ".json", ".txt", ".xml", ".svg", ".webmanifest", ".map", ".csv"}
CTYPE = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
         ".mjs": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json",
         ".svg": "image/svg+xml", ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".gif": "image/gif", ".ico": "image/x-icon", ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf",
         ".txt": "text/plain; charset=utf-8", ".xml": "application/xml", ".webmanifest": "application/manifest+json",
         ".mp4": "video/mp4", ".webm": "video/webm", ".pdf": "application/pdf", ".avif": "image/avif"}
# Fetch Standard «bad ports»: the trap and the servers never listen on one of them
BAD_PORTS = {0, 1, 7, 9, 11, 13, 15, 17, 19, 20, 21, 22, 23, 25, 37, 42, 43, 53, 69, 77, 79, 87, 95, 101, 102, 103, 104,
             109, 110, 111, 113, 115, 117, 119, 123, 135, 137, 139, 143, 161, 179, 389, 427, 465, 512, 513, 514, 515, 526,
             530, 531, 532, 540, 548, 554, 556, 563, 587, 601, 636, 989, 990, 993, 995, 1719, 1720, 1723, 2049, 3659, 4045,
             4190, 5060, 5061, 6000, 6566, 6665, 6666, 6667, 6668, 6669, 6679, 6697, 10080}
DEAD_PROXY = "http://127.0.0.1:9"
# The own server and the trap listen on 127.0.0.2, the canary on 127.0.0.1. WebKit on Windows (curl) matches the
# bypass list by host only, a port in an entry is not honoured (debug run 08:08: "Could not connect to server" for the
# trap with the entry 127.0.0.1:<port>). So WebKit bypasses the host 127.0.0.2, where only the two own servers listen;
# every other loopback address and port, the canary on 127.0.0.1 included, stays behind the dead proxy.
OWN_HOST = "127.0.0.2"
DELAY_RE = re.compile(r"\.(?:woff2?|ttf|otf)$|^assets/scene2/.*\.webp$")


class EnvError(Exception):
    """The environment or the test itself is broken: exit code 2."""


def say(msg: str) -> None:
    print(msg, flush=True)


# ================================================================================================ guard (before Playwright)
def guard() -> str | None:
    night = sorted(k for k in os.environ if k.upper().startswith("NIGHT_"))
    if night:
        return f"NIGHT_* variable set: {night}"
    if os.environ.get("RIELTOR_SECTIONS_DAY") != "1":
        return "RIELTOR_SECTIONS_DAY=1 is not set"
    now = _dt.datetime.now()
    if not (DAY_FROM <= now.hour < DAY_TO):
        return f"local time {now:%H:%M} is outside {DAY_FROM:02d}:00-{DAY_TO:02d}:00"
    return None


# ================================================================================================ git and file sets
def git(*args: str) -> bytes:
    r = subprocess.run(["git", *args], cwd=str(ROOT), capture_output=True)
    if r.returncode != 0:
        raise EnvError(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return r.stdout


def base_file(rel: str, ref: str = BASE_REF) -> bytes:
    return git("show", f"{ref}:{rel}")


def red_base_file(rel: str) -> bytes:
    return base_file(rel, RED_BASE_REF)


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def load_release() -> dict[str, bytes]:
    out = {}
    for rel in git("ls-files", "-z").decode("utf-8").split("\0"):
        if not rel or SERVE_EXCLUDE.search(rel):
            continue
        p = ROOT / rel
        if p.is_file():
            out[rel] = p.read_bytes()
    return out


def load_committed(ref: str, sha: str) -> dict[str, bytes]:
    """The served file set of a commit (BASE_SHA or RED_BASE_SHA); a worktree file is reused only when its git blob hash
    equals the blob of that commit."""
    if git("rev-parse", ref).decode().strip() != sha:
        raise EnvError(f"{ref} is not {sha}")
    out = {}
    for line in git("ls-tree", "-r", "-z", ref).decode("utf-8").split("\0"):
        if not line:
            continue
        meta, rel = line.split("\t", 1)
        mode, typ, blob = meta.split()
        if typ != "blob" or SERVE_EXCLUDE.search(rel):
            continue
        p = ROOT / rel
        data = p.read_bytes() if p.is_file() else None
        out[rel] = data if data is not None and blob_sha(data) == blob else base_file(rel, ref)
    return out


def load_base() -> dict[str, bytes]:
    return load_committed(BASE_REF, BASE_SHA)


def load_red_base() -> dict[str, bytes]:
    return load_committed(RED_BASE_REF, RED_BASE_SHA)


def ext(rel: str) -> str:
    return os.path.splitext(rel)[1].lower()


class Served:
    """Builds the served body of a file: the working API address goes to the trap; a remaining one is code 2."""

    def __init__(self, trap_origin: str):
        self.trap = trap_origin.encode()
        self.trap_host = trap_origin.split("://", 1)[1].encode()

    def body(self, rel: str, data: bytes | None) -> bytes | None:
        if data is None:
            return None
        if ext(rel) in TEXT_EXT:
            data = data.replace(API.encode(), self.trap).replace(API_HOST.encode(), self.trap_host)
        if API_HOST.encode() in data:
            raise EnvError(f"the working API address is left in the served {rel}")
        return data

    def set(self, src: dict[str, bytes]) -> dict[str, bytes]:
        return {rel: self.body(rel, data) for rel, data in src.items()}


# ================================================================================================ catalog helpers
CAT_KEY = "window.USLUGI_CATALOG = "


def parse_catalog(text: str) -> dict:
    i = text.index(CAT_KEY) + len(CAT_KEY)
    obj, _ = json.JSONDecoder().raw_decode(text[i:])
    return obj


def catalog_text(src_text: str, cat: dict) -> str:
    i = src_text.index(CAT_KEY)
    _, end = json.JSONDecoder().raw_decode(src_text[i + len(CAT_KEY):])
    return src_text[:i] + CAT_KEY + json.dumps(cat, ensure_ascii=False, indent=1) + src_text[i + len(CAT_KEY) + end:]


def fmt_price(kop: int) -> str:
    rub, k = divmod(kop, 100)
    return f"{rub:,}".replace(",", NB) + (f",{k:02d}" if k else "") + NB + "₽"


def sub_open(cat: dict) -> bool:
    return cat["subscription"].get("enabled", True) is not False


def built_order(cat: dict) -> list[tuple[str, str]]:
    """The order in which build() makes the tiles: (data-kind, id)."""
    sub = cat["subscription"]
    out = [("subscription", sub["id"])] if sub_open(cat) else []
    out += [("service", s["id"]) for s in cat["services"]]
    out += [("bundle", b["id"]) for b in cat.get("bundles", [])]
    out += [("backlog", b["id"]) for b in cat["backlog"]]
    if not sub_open(cat):
        out.append(("subscription", sub["id"]))
    return out


def expected_grid(cat: dict) -> list[tuple[str, str | None]]:
    """The TZ rule table, written independently of the page code."""
    top, sec = [], {k: [] for k in SECTION_KEYS}
    for kind, i in built_order(cat):
        if kind == "subscription" and sub_open(cat):
            top.append(("card", i))
        elif kind == "service" and i in RENT:
            sec["arenda"].append(("card", i))
        elif kind == "service" and i in SALE:
            sec["prodazha"].append(("card", i))
        else:
            sec["drugie"].append(("card", i))
    if not any(k == "service" and i == STUB_ID for k, i in built_order(cat)):
        sec["arenda"].append(("stub", None))
    out = list(top)
    for key in SECTION_KEYS:
        if sec[key]:
            out.append(("h", key))
            out += sec[key]
    return out


def open_items(cat: dict) -> list[tuple[str, str, str | None]]:
    """(data-kind, id, price label) of every service and bundle that can be ordered on the site."""
    out = [("service", s["id"], s.get("price_label") or fmt_price(s["price_kop"])) for s in cat["services"] if s["enabled"]]
    out += [("bundle", b["id"], b.get("price_label") or fmt_price(b["price_kop"])) for b in cat.get("bundles", []) if b["enabled"]]
    return out


def closed_ids(cat: dict) -> list[str]:
    out = [s["id"] for s in cat["services"] if not s["enabled"]]
    out += [b["id"] for b in cat.get("bundles", []) if not b["enabled"]]
    out += [b["id"] for b in cat["backlog"]]
    if not sub_open(cat):
        out.append(cat["subscription"]["id"])
    # the stub id is a closed id only while the catalog does not open the service (a closed service is in the list already)
    if not any(s["id"] == STUB_ID and s["enabled"] for s in cat["services"]):
        out.append(STUB_ID)
    return out


# ================================================================================================ servers
def bind_server(handler_cls, host: str = OWN_HOST) -> ThreadingHTTPServer:
    for _ in range(50):
        srv = ThreadingHTTPServer((host, 0), handler_cls)
        if srv.server_port not in BAD_PORTS:
            srv.daemon_threads = True
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            return srv
        srv.server_close()
    raise EnvError("no free port outside the bad-port list")


class SiteServer:
    """Serves the current file map from memory. No redirects, no Location headers, no external addresses."""

    def __init__(self):
        self.files: dict[str, bytes | None] = {}
        self.delay: re.Pattern | None = None
        self.no_store: set[str] = set()      # paths answered with Cache-Control: no-store (the WebKit no-bfcache return)
        self.log: list[tuple[str, str]] = []
        site = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def handle(self):
                try:
                    super().handle()
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                    pass      # the browser dropped a connection it no longer needs (navigation away): not a fault

            def log_message(self, *a):
                pass

            def handle_any(self):
                site.log.append((self.command, self.path))
                n = int(self.headers.get("Content-Length") or 0)
                if n:
                    self.rfile.read(n)
                rel = unquote(urlsplit(self.path).path).lstrip("/")
                if rel == "" or rel.endswith("/"):
                    rel += "index.html"
                body = site.files.get(rel) if self.command in ("GET", "HEAD") else None
                if body is not None and site.delay is not None and site.delay.search(rel):
                    time.sleep(1.0)
                if body is None:
                    data = b"not found"
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain")
                else:
                    data = body
                    self.send_response(200)
                    self.send_header("Content-Type", CTYPE.get(ext(rel), "application/octet-stream"))
                    self.send_header("Cache-Control", "no-store" if rel in site.no_store else "no-cache")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    try:
                        self.wfile.write(data)
                    except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                        pass      # the browser dropped a request it no longer needs (navigation away): not a fault

            do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = handle_any

        self.srv = bind_server(H)
        self.origin = f"http://{OWN_HOST}:{self.srv.server_port}"

    def serve(self, files: dict[str, bytes | None], delay: re.Pattern | None = None, no_store: set[str] | None = None):
        self.files, self.delay, self.no_store = files, delay, set(no_store or ())

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class Trap:
    """The stand-in of the API address: logs every request (preflight too) and answers 503."""

    def __init__(self, name: str):
        self.hits: list[tuple[str, str]] = []
        trap = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def handle(self):
                try:
                    super().handle()
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                    pass      # the browser dropped a connection it no longer needs (navigation away): not a fault

            def log_message(self, *a):
                pass

            def handle_any(self):
                trap.hits.append((self.command, self.path))
                n = int(self.headers.get("Content-Length") or 0)
                if n:
                    self.rfile.read(n)
                data = (name + ": refused").encode()
                self.send_response(503)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                if self.command != "HEAD":
                    try:
                        self.wfile.write(data)
                    except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                        pass      # the browser dropped a request it no longer needs (navigation away): not a fault
                self.close_connection = True

            do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = handle_any

        host = "127.0.0.1" if name == "canary" else OWN_HOST
        self.srv = bind_server(H, host)
        self.origin = f"http://{host}:{self.srv.server_port}"

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


# ================================================================================================ page scripts
INIT_JS = """
(() => {
  document.addEventListener('securitypolicyviolation', e => {
    try { window.__avCsp && window.__avCsp(e.violatedDirective + ' ' + e.blockedURI); } catch (x) {}
  });
  window.addEventListener('pageshow', e => {
    try { window.__avPageshow && window.__avPageshow(!!e.persisted); } catch (x) {}
  });
  // S6: the page may scroll only on a plain open; the calls of scrollIntoView in this document are counted, because a
  // browser that restores its own place after load hides a wrong scroll (Chromium did so for the mutant M10)
  window.__avSiv = 0;
  const siv = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function () { window.__avSiv++; return siv.apply(this, arguments); };
})();
"""

MOCK_FETCH = """
(() => {
  window.__calls = [];
  window.fetch = function (url, opts) {
    const o = opts || {};
    let h = o.headers || {};
    if (h && typeof h.forEach === 'function' && !Array.isArray(h)) { const x = {}; h.forEach((v, k) => { x[k] = v; }); h = x; }
    window.__calls.push({ url: String(url), method: o.method || 'GET', headers: JSON.parse(JSON.stringify(h)),
                          body: typeof o.body === 'string' ? o.body : null });
    return Promise.resolve({ ok: false, status: 503, headers: { get: () => null },
                             json: () => Promise.resolve({ error: 'service_disabled' }) });
  };
})();
"""

HDR_JS = "(() => { const h = document.querySelector('[data-chrome]'); return h ? h.getBoundingClientRect().bottom : 0; })()"

AREAS_JS = """() => {
  const h = document.querySelector('[data-chrome]'); const hb = h ? h.getBoundingClientRect().bottom : 0;
  const links = [...document.querySelectorAll('main nav.rl-areas a')];
  return { hb, iw: innerWidth, ih: innerHeight, sy: scrollY, links: links.map(a => {
    const r = a.getBoundingClientRect(), i = 3;
    const pts = [[(r.left + r.right) / 2, (r.top + r.bottom) / 2], [r.left + i, r.top + i], [r.right - i, r.top + i],
                 [r.left + i, r.bottom - i], [r.right - i, r.bottom - i]];
    const hits = pts.map(([x, y]) => { const e = document.elementFromPoint(x, y); return !!e && (e === a || a.contains(e)); });
    const c = a.cloneNode(true);                    // what a screen reader reads: the [aria-hidden] arrow is left out
    c.querySelectorAll('[aria-hidden="true"]').forEach(x => x.remove());
    const t = c.querySelector('.rl-area-t'), d = c.querySelector('.rl-area-d');
    return { href: a.getAttribute('href'), title: t ? t.textContent.trim() : null, desc: d ? d.textContent.trim() : null,
             text: c.textContent.replace(/\\s+/g, ' ').trim(), l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width,
             h: r.height, hits };
  }) };
}"""

GRID_JS = """() => {
  const g = document.getElementById('uslugi-tiles');
  const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
  const dup = ids.filter((x, i) => ids.indexOf(x) !== i);
  const gr = g ? g.getBoundingClientRect() : null;
  const kids = g ? [...g.children].map(e => {
    const r = e.getBoundingClientRect();
    let kind = 'other';
    if (e.hasAttribute('data-section')) kind = 'h';
    else if (e.hasAttribute('data-uslugi-id')) kind = 'card';
    else if (e.classList.contains('rl-tile--stub')) kind = 'stub';
    const t = e.querySelector('.rl-title'), s = e.querySelector('.rl-soon'), p = e.querySelector('.rl-price');
    return { kind, tag: e.tagName, section: e.getAttribute('data-section'), id: e.getAttribute('data-uslugi-id'),
      dkind: e.getAttribute('data-kind'), enabled: e.getAttribute('data-enabled'), elId: e.id || null,
      tabindex: e.getAttribute('tabindex'), text: e.innerText, titleTag: t ? t.tagName : null,
      title: t ? t.textContent.trim() : (kind === 'h' ? e.textContent.trim() : null), soon: s ? s.textContent.trim() : null,
      price: p ? p.textContent : null, links: e.querySelectorAll('a').length, buttons: e.querySelectorAll('button').length,
      x: r.left, y: r.top, w: r.width, h: r.height };
  }) : [];
  return { build: g ? g.getAttribute('data-build') : null, gw: gr ? gr.width : 0, gx: gr ? gr.left : 0, dup, kids,
    anchors: [...document.querySelectorAll('.rl-anchor')].map(e => e.id),
    fallback: document.querySelectorAll('.uslugi-fallback').length, pay: document.querySelectorAll('.rl-pay').length };
}"""

TARGET_JS = """(key) => {
  const e = document.getElementById(key); const h = document.querySelector('[data-chrome]');
  const hb = h ? h.getBoundingClientRect().bottom : 0;
  if (!e) return { missing: true, hb, ih: innerHeight, sy: scrollY, url: location.href };
  const r = e.getBoundingClientRect();
  return { tag: e.tagName, anchor: e.classList.contains('rl-anchor'), section: e.getAttribute('data-section'),
           top: r.top, bottom: r.bottom, hb, ih: innerHeight, sy: scrollY, url: location.href };
}"""

FALLBACK_JS = """() => {
  const u = document.querySelector('.uslugi-fallback'); const h = document.querySelector('[data-chrome]');
  const hb = h ? h.getBoundingClientRect().bottom : 0;
  if (!u) return null;
  const r = u.getBoundingClientRect();
  return { top: r.top, h: r.height, hb, ih: innerHeight,
           bots: [...u.querySelectorAll('li a.uslugi-btn')].map(a => ({ href: a.getAttribute('href'), vis: a.getBoundingClientRect().height > 0,
                  id: a.closest('li').getAttribute('data-uslugi-id') })) };
}"""

FOCUS_JS = """(key) => {
  const a = document.activeElement, g = document.getElementById('uslugi-tiles');
  const what = a ? a.tagName + '.' + (a.className || '') : null;
  if (!a || !g || a === g || !g.contains(a)) return { ok: false, what };
  let c = a; while (c.parentElement !== g) c = c.parentElement;
  let p = c; while (p && !p.hasAttribute('data-section')) p = p.previousElementSibling;
  return { ok: !!p && p !== c && p.getAttribute('data-section') === key, what, sec: p ? p.getAttribute('data-section') : null };
}"""


# ================================================================================================ the run
class Target:
    """One served release: its source files, its served bodies and every variant built from it (before any browser)."""

    def __init__(self, name: str, src: dict[str, bytes], served: dict[str, bytes], sv: Served):
        self.name, self.src, self.served, self.sv = name, src, served, sv
        self.cat_src = src["uslugi.catalog.js"].decode("utf-8")
        self.cat = parse_catalog(self.cat_src)
        self.variants: dict[str, dict[str, bytes | None]] = {}
        self.missing: dict[str, str] = {}       # variant -> why it could not be built (S13 on a page without sections)

    def files(self, variant: str | None = None) -> dict[str, bytes | None]:
        if not variant:
            return self.served
        d = dict(self.served)
        d.update(self.variants[variant])
        return d


S13_FAULTS = {
    # name: (find in rieltor.js, inserted text after it, expected data-build, expected console code, hash to open)
    "plan": ("  function planSections(built) {\n", "    throw new Error('S13 plan');\n", "flat", "flat", ""),
    "heading": ("  function sectionHeading(s) {\n", "    if (s.key === 'arenda') throw new Error('S13 heading');\n", "flat", "flat", ""),
    "ids": ("  function moveIds() {\n", "    throw new Error('S13 ids');\n", "ok", "ids", ""),
    "scroll": ("  function openedAt() {\n", "    throw new Error('S13 scroll');\n", "ok", "scroll", "#arenda"),
    "build": ("  function build() {\n", "    throw new Error('S13 build');\n", "fallback", "build", ""),
}


def build_variants(t: Target, old: Target) -> None:
    """The variants of a served release; `old` is the page before the sections (RED_BASE_SHA): the «old» files of S12."""
    sv = t.sv
    cat = t.cat

    def cat_variant(obj) -> dict:
        return {"uslugi.catalog.js": sv.body("uslugi.catalog.js", catalog_text(t.cat_src, obj).encode("utf-8"))}

    # S7: a failed catalog
    t.variants["s7-cat404"] = {"uslugi.catalog.js": None}
    t.variants["s7-syntax"] = {"uslugi.catalog.js": sv.body("uslugi.catalog.js", (CAT_KEY + "{\"services\": [").encode())}
    t.variants["s7-empty"] = {"uslugi.catalog.js": b""}
    broken = json.loads(json.dumps(cat))
    broken["services"][len(broken["services"]) // 2]["price_kop"] = "broken"
    t.variants["s7-broken"] = cat_variant(broken)
    # S9: fixed catalogs
    c = json.loads(json.dumps(cat))
    c["services"].reverse()
    c["backlog"].reverse()
    t.variants["s9-shuffled"] = cat_variant(c)
    # yurproverka-arenda open and closed (one card, no stub): the flag of the service itself while the catalog has it
    # (since 6b3e328), otherwise a copy of invest-podbor under this id
    has_yra = any(s["id"] == STUB_ID for s in cat["services"])
    for on in (True, False):
        c = json.loads(json.dumps(cat))
        y = next((s for s in c["services"] if s["id"] == STUB_ID), None)
        if y is None:
            y = json.loads(json.dumps(next(s for s in cat["services"] if s["id"] == "invest-podbor")))
            y.update(id=STUB_ID, title=STUB_TITLE, skill=STUB_ID)
            c["services"].append(y)
        y["enabled"] = on
        t.variants["s9-yra-on" if on else "s9-yra-off"] = cat_variant(c)
    # without the service in the catalog (while the release catalog has it) the «скоро» stub ends «Аренда»
    if has_yra:
        c = json.loads(json.dumps(cat))
        c["services"] = [s for s in c["services"] if s["id"] != STUB_ID]
        t.variants["s9-yra-out"] = cat_variant(c)
    c = json.loads(json.dumps(cat))
    c["subscription"]["enabled"] = True
    for b in c.get("bundles", []):
        b["enabled"] = True
    t.variants["s9-open-sub-bundle"] = cat_variant(c)
    c = json.loads(json.dumps(cat))
    u = json.loads(json.dumps(next(s for s in cat["services"] if s["id"] == "dkp")))
    u.update(id="novaya-usluga", title="Новая услуга для проверки", enabled=True)
    c["services"].insert(2, u)
    t.variants["s9-unknown"] = cat_variant(c)
    c = json.loads(json.dumps(cat))
    c["services"] = [s for s in c["services"] if s["id"] not in SALE]
    t.variants["s9-empty-section"] = cat_variant(c)
    # S12: the 8 mixes of HTML, JS and CSS
    files = {"html": "rieltor/index.html", "js": "rieltor/rieltor.js", "css": "rieltor/rieltor.css"}
    for h in ("old", "new"):
        for j in ("old", "new"):
            for s in ("old", "new"):
                pick = {"html": h, "js": j, "css": s}
                t.variants[f"s12-html_{h}-js_{j}-css_{s}"] = {
                    rel: (old.served if pick[k] == "old" else t.served)[rel] for k, rel in files.items()}
    # S13: faults in the served rieltor.js
    js = t.src["rieltor/rieltor.js"].decode("utf-8")
    for name, (find, ins, *_rest) in S13_FAULTS.items():
        n = js.count(find)
        if n != 1:
            t.missing["s13-" + name] = f"the fault point {find.strip()!r} occurs {n} times"
            continue
        t.variants["s13-" + name] = {"rieltor/rieltor.js": sv.body("rieltor/rieltor.js", js.replace(find, find + ins).encode("utf-8"))}


class Rec:
    def __init__(self):
        self.req: list[str] = []
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.csp: list[str] = []
        self.pageshow: list[bool] = []


class View:
    def __init__(self, run: "Run", br, w=1440, h=900, js=True, mock=False, nobf=False):
        self.run = run
        self.rec = Rec()
        self.ctx = br.new_context(viewport={"width": w, "height": h}, locale="ru-RU", java_script_enabled=js,
                                  service_workers="block")
        rec = self.rec
        self.ctx.on("request", lambda r: rec.req.append(r.url))
        if js:
            self.ctx.expose_binding("__avCsp", lambda src, v: rec.csp.append(str(v)))
            self.ctx.expose_binding("__avPageshow", lambda src, v: rec.pageshow.append(bool(v)))
            self.ctx.add_init_script(INIT_JS)
            if nobf:      # an unload handler keeps a page out of the back/forward cache (with no-store on the HTML)
                self.ctx.add_init_script("addEventListener('unload', function () {});")
            if mock:
                self.ctx.add_init_script(MOCK_FETCH)
        self.pg = self.ctx.new_page()
        self.pg.on("pageerror", lambda e: rec.errors.append("pageerror: " + str(e)[:160]))
        self.pg.on("console", self._console)

    def _console(self, m):
        if m.type == "error":
            self.rec.errors.append("console: " + m.text[:160])
        elif m.type in ("warning", "warn"):
            self.rec.warnings.append(m.text[:200])

    def goto(self, path=PAGE, wait=250):
        self.pg.goto(self.run.site.origin + path, wait_until="load", timeout=30000)
        self.pg.wait_for_timeout(wait)

    def close(self):
        try:
            self.ctx.close()
        except Exception:
            pass


class Run:
    def __init__(self, p, site: SiteServer, trap: Trap, canary: Trap, target: Target, base: Target, *, webkit=True,
                 only: set[str] | None = None, repeat=1, base_s8: dict | None = None, label=""):
        self.p, self.site, self.trap, self.canary = p, site, trap, canary
        self.t, self.base = target, base
        self.webkit, self.only, self.repeat = webkit, only, repeat
        self.fails: dict[str, list[str]] = {c: [] for c in CHECKS}
        self.ran: set[str] = set()
        self.stray: list[str] = []
        self.base_s8 = base_s8 if base_s8 is not None else {}
        self.label = label
        self.notes: list[str] = []

    # ---------------------------------------------------------------- plumbing
    def wants(self, cid: str) -> bool:
        return self.only is None or cid in self.only

    def fail(self, cid: str, msg: str):
        self.fails[cid].append(msg)

    def launch(self, kind: str, bfcache=False):
        bypass = f"{OWN_HOST}:{self.site.srv.server_port},{OWN_HOST}:{self.trap.srv.server_port}"
        try:
            if kind == "chromium":
                # Chromium evaluates the bypass rules from the last one back. Playwright appends `<-loopback>` at the
                # end unless the list already has it, and that last rule would send the two own ports to the dead
                # proxy as well (seen in the debug run 08:00, ERR_PROXY_CONNECTION_FAILED). So `<-loopback>` goes
                # first: the two ports match before it, every other loopback port stays behind the proxy.
                proxy = {"server": DEAD_PROXY, "bypass": "<-loopback>," + bypass}
                # bfcache: the headless shell disables it in its delegate (debug run 08:05:
                # BackForwardCacheDisabledForDelegate), so this set runs the full Chromium in the new headless mode
                kw = {"ignore_default_args": ["--disable-back-forward-cache"], "channel": "chromium"} if bfcache else {}
                return self.p.chromium.launch(proxy=proxy, **kw)
            return self.p.webkit.launch(proxy={"server": DEAD_PROXY, "bypass": OWN_HOST})
        except Exception as e:
            raise EnvError(f"{kind} does not start: {str(e).strip().splitlines()[0][:200]}")

    def control(self, br, name: str):
        """No route handlers: the dead proxy aborts a foreign host, a loopback port outside the bypass is not reached,
        the trap logs a deliberate request, the own server answers; the request log of the context sees all of it."""
        ctx = br.new_context(service_workers="block")
        seen: list[str] = []
        ctx.on("request", lambda r: seen.append(r.url))
        # every probe opens its own page: a failed load still commits an error page, which interrupted the next
        # goto in the same page (debug run 08:26, chromium-bfcache: «is interrupted by another navigation»)
        bad = []
        try:
            try:
                ctx.new_page().goto("http://blocked.invalid/", timeout=15000)
                bad.append("http://blocked.invalid/ was answered")
            except Exception as e:
                self.notes.append(f"control {name}: blocked.invalid -> {str(e).strip().splitlines()[0][:90]}")
            n0 = len(self.canary.hits)
            try:
                ctx.new_page().goto(self.canary.origin + "/canary", timeout=15000)
                bad.append("a loopback port outside the bypass list was reached")
            except Exception:
                pass
            if len(self.canary.hits) != n0:
                bad.append("the canary server got a request: loopback is not behind the proxy")
            t0 = len(self.trap.hits)
            try:
                ctx.new_page().goto(self.trap.origin + f"/control-{name}", timeout=15000)
            except Exception as e:
                bad.append(f"the trap is not reachable directly: {str(e).splitlines()[0][:220]}")
            if not any(pth == f"/control-{name}" for _, pth in self.trap.hits[t0:]):
                bad.append("the trap did not log the deliberate request")
            self.site.serve(self.t.served)
            r = ctx.new_page().goto(self.site.origin + "/robots.txt", timeout=15000)
            if not r or r.status != 200:
                bad.append("the own server did not answer")
        except Exception as e:
            bad.append(f"control crashed: {str(e).strip().splitlines()[0][:120]}")
        finally:
            ctx.close()
        for u in ("http://blocked.invalid/", self.canary.origin + "/canary", self.trap.origin + f"/control-{name}",
                  self.site.origin + "/robots.txt"):
            if u not in seen:
                bad.append(f"the request log of the context missed {u}")
        self.trap.hits.clear()
        if bad:
            raise EnvError(f"network control in {name}: " + "; ".join(bad))
        say(f"CONTROL {name} ok (dead proxy, canary, trap, own server, request log)")

    def view(self, br, files=None, delay=None, no_store=None, **kw) -> View:
        self.site.serve(files if files is not None else self.t.served, delay, no_store)
        return View(self, br, **kw)

    def done(self, cid: str, v: View, allow_errors=False, where=""):
        """Closes a scenario: foreign requests, trap hits, errors and CSP violations of its context."""
        v.close()
        self.ran.add(cid)
        own = self.site.origin + "/"
        foreign = [u for u in v.rec.req if not u.startswith(own) and not u.startswith(("data:", "blob:", "about:"))]
        if foreign:
            self.fail(cid, f"{where}: request not to the own server: {foreign[:2]}")
        if self.trap.hits:
            self.fail(cid, f"{where}: the trap got {len(self.trap.hits)} request(s): {self.trap.hits[:2]}")
            self.trap.hits.clear()
        if v.rec.csp:
            self.fail(cid, f"{where}: CSP violation {v.rec.csp[:2]}")
        if v.rec.errors and not allow_errors:
            self.fail(cid, f"{where}: page errors {v.rec.errors[:2]}")
            self.stray.append(f"{cid} {where}: {v.rec.errors[0]}")

    def safe(self, cid: str, where: str, fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except Exception as e:
            self.ran.add(cid)
            self.fail(cid, f"{where}: {type(e).__name__}: {str(e).strip().splitlines()[0][:160] if str(e).strip() else ''}")
            return None

    # ---------------------------------------------------------------- S1
    def s1(self, br, bname):
        for w, h in S1_VIEWPORTS:
            self.safe("S1", f"{bname} {w}x{h}", self._s1, br, bname, w, h)

    def _s1(self, br, bname, w, h):
        v = self.view(br, w=w, h=h)
        try:
            v.goto()
            a = v.pg.evaluate(AREAS_JS)
        finally:
            self.done("S1", v, where=f"{bname} {w}x{h}")
        where = f"{bname} {w}x{h}"
        if a["sy"] != 0:
            self.fail("S1", f"{where}: scrollY={a['sy']} at load")
        L = a["links"]
        if len(L) != 2:
            self.fail("S1", f"{where}: {len(L)} area links under h1 (expected 2)")
            return
        if L[0]["title"] != "Продажа" or L[1]["title"] != "Аренда":
            self.fail("S1", f"{where}: order {[x['title'] for x in L]}")
        p, r = L[0], L[1]
        if not (p["t"] < r["t"] - 1 or (abs(p["t"] - r["t"]) <= 1 and p["l"] < r["l"])):
            self.fail("S1", f"{where}: «Продажа» is not first on the screen")
        for x in L:
            box = f"l={x['l']:.0f} t={x['t']:.0f} r={x['r']:.0f} b={x['b']:.0f}"
            if x["t"] < a["hb"] - 0.5 or x["b"] > a["ih"] + 0.5 or x["l"] < -0.5 or x["r"] > a["iw"] + 0.5:
                self.fail("S1", f"{where}: «{x['title']}» not fully under the header and on the screen ({box}, header {a['hb']:.0f})")
            if not all(x["hits"]):
                self.fail("S1", f"{where}: «{x['title']}» covered at points {x['hits']} ({box})")

    # ---------------------------------------------------------------- S2, S3, S4 (one page)
    def s234(self, br):
        v = self.view(br)
        try:
            v.goto()
            a = v.pg.evaluate(AREAS_JS)
            g = v.pg.evaluate(GRID_JS)
        finally:
            for c in ("S2", "S3", "S4"):
                if self.wants(c):
                    self.done(c, v, where="chromium 1440")
        if self.wants("S2"):
            self._s2(a)
        if self.wants("S3"):
            self._s3(g)
        if self.wants("S4"):
            self._s4(g)

    def _s2(self, a):
        L = {x["title"]: x for x in a["links"]}
        for key, title, desc in AREAS:
            x = L.get(title)
            if not x:
                self.fail("S2", f"no area «{title}»")
                continue
            if x["desc"] != desc or x["text"] != f"{title} {desc}":
                self.fail("S2", f"«{title}»: text {x['text']!r} != {title + ' ' + desc!r}")
        cat = self.t.cat
        st = {s["id"]: bool(s["enabled"]) for s in cat["services"]}
        rent_desc = AREAS[1][2]
        if "скоро" in rent_desc and (st.get("arenda") or st.get(STUB_ID)):
            self.fail("S2", "«Аренда» says «скоро» but the catalog opens arenda or yurproverka-arenda")
        if not st.get("invest-podbor"):
            self.fail("S2", "«Аренда» names «Инвестподбор» as open but the catalog closes it")
        closed_sale = [i for i in SALE if not st.get(i)]
        if closed_sale:
            self.fail("S2", f"«Продажа» has no «скоро» but the catalog closes {closed_sale}")

    def _s3(self, g):
        sha = self.t.cat.get("sha256")
        if sha != CATALOG_SHA:
            self.fail("S3", f"catalog sha256 {sha} != the reference {CATALOG_SHA[:12]}: update the references first")
        seq = [(k["kind"], k["section"] if k["kind"] == "h" else (k["id"] if k["kind"] == "card" else None)) for k in g["kids"]]
        if seq != S3_GRID:
            self.fail("S3", f"grid sequence {seq} != the reference")
        ids = [k["id"] for k in g["kids"] if k["kind"] == "card"]
        if ids != S3_IDS:
            self.fail("S3", f"data-uslugi-id sequence {ids} != {S3_IDS}")
        for k in g["kids"]:
            if k["kind"] == "h" and k["tag"] != "H2":
                self.fail("S3", f"section heading «{k['title']}» is {k['tag']}, not H2")
            if k["kind"] in ("card", "stub") and k["titleTag"] != "H3":
                self.fail("S3", f"card {k['id']} title is {k['titleTag']}, not H3")
            if k["kind"] == "other":
                self.fail("S3", f"an unknown child of the grid: {k['tag']}")
        heads = {k["section"]: k for k in g["kids"] if k["kind"] == "h"}
        for key in ("prodazha", "arenda"):
            hd = heads.get(key)
            if hd and (hd["elId"] != key or hd["tabindex"] != "-1"):
                self.fail("S3", f"heading {key}: id={hd['elId']!r} tabindex={hd['tabindex']!r}")
        if g["anchors"]:
            self.fail("S3", f"static anchors left: {g['anchors']}")
        if g["dup"]:
            self.fail("S3", f"repeated ids: {sorted(set(g['dup']))}")
        known = {s["id"] for s in self.t.cat["services"]}
        unknown = [k["id"] for k in g["kids"] if k["kind"] == "card" and k["dkind"] == "service" and k["id"] not in set(SALE + RENT)]
        if unknown:
            self.fail("S3", f"unknown services: {unknown}")
        built = built_order(self.t.cat)
        for kind, i in built:
            n = sum(1 for k in g["kids"] if k["kind"] == "card" and k["id"] == i and k["dkind"] == kind)
            if n != 1:
                self.fail("S3", f"card {kind}:{i} appears {n} times")
        if len([k for k in g["kids"] if k["kind"] == "card"]) != len(built):
            self.fail("S3", "the number of cards differs from the catalog")
        if g["build"] != "ok":
            self.fail("S3", f"data-build={g['build']!r}")
        if g["fallback"]:
            self.fail("S3", "the static list was not replaced")
        _ = known

    def _s4(self, g):
        kids = g["kids"]
        idx = [i for i, k in enumerate(kids) if k["kind"] == "h" and k["section"] == "arenda"]
        if len(idx) != 1:
            self.fail("S4", f"{len(idx)} «Аренда» headings")
        else:
            sec = []
            for k in kids[idx[0] + 1:]:
                if k["kind"] == "h":
                    break
                sec.append(k)
            got = [(k["kind"], k["id"]) for k in sec]
            # the order of the catalog: yurproverka-arenda is its 3rd service; no stub while the catalog has it (S9)
            if got != [("card", "yurproverka-arenda"), ("card", "arenda"), ("card", "stavka-arendy"), ("card", "invest-podbor")]:
                self.fail("S4", f"«Аренда» holds {got}")
            stubs = [k for k in sec if k["kind"] == "stub"]
            if stubs:
                s = stubs[0]
                if s["title"] != STUB_TITLE:
                    self.fail("S4", f"stub title {s['title']!r}")
                if s["soon"] != "скоро":
                    self.fail("S4", "the stub has no «скоро» label")
                if re.sub(r"\s+", " ", s["text"]).strip() not in (f"скоро {STUB_TITLE}", f"{STUB_TITLE} скоро"):
                    self.fail("S4", f"the stub says more than its title: {s['text']!r}")
        for k in kids:
            if k["kind"] in ("card", "stub") and k["soon"]:
                if k["links"] or k["buttons"] or "₽" in (k["text"] or ""):
                    self.fail("S4", f"«скоро» card {k['id'] or 'stub'}: links={k['links']} buttons={k['buttons']} ₽={'₽' in k['text']}")

    # ---------------------------------------------------------------- S5
    def s5(self, br, bname):
        for w, h in ((1440, 900), (390, 664)):
            for key, title, _ in AREAS:
                for how in ("click", "enter"):
                    self.safe("S5", f"{bname} {w} {how} {key}", self._s5_one, br, bname, w, h, key, title, how)
            self.safe("S5", f"{bname} {w} back/forward", self._s5_seq, br, bname, w, h)

    def _at_place(self, cid, where, t, need_h2_key=None):
        if t is None or t.get("missing"):
            self.fail(cid, f"{where}: no element with the target id")
            return False
        ok = True
        if need_h2_key and not (t["tag"] == "H2" and t["section"] == need_h2_key):
            self.fail(cid, f"{where}: the target is {t['tag']}{' (static anchor)' if t.get('anchor') else ''}, not the section heading")
            ok = False
        # the target starts under the header; a target that fits between the header and the bottom must fit fully
        # (a heading), a taller one (the #uslugi section) cannot, its start is the place
        fits = t["bottom"] - t["top"] <= t["ih"] - t["hb"]
        if not (t["hb"] - 1 <= t["top"] <= t["hb"] + PLACE_SLACK) or (fits and t["bottom"] > t["ih"]):
            self.fail(cid, f"{where}: target top={t['top']:.0f} bottom={t['bottom']:.0f} header={t['hb']:.0f} viewport={t['ih']}")
            ok = False
        return ok

    def _s5_one(self, br, bname, w, h, key, title, how):
        where = f"{bname} {w} {how} {key}"
        v = self.view(br, w=w, h=h)
        try:
            v.goto()
            link = v.pg.locator("main nav.rl-areas a", has_text=title)
            if link.count() != 1:
                self.fail("S5", f"{where}: {link.count()} links «{title}»")
                return
            if how == "click":
                link.click()
            else:
                link.focus()
                v.pg.keyboard.press("Enter")
            v.pg.wait_for_timeout(300)
            t = v.pg.evaluate(TARGET_JS, key)
            if not (t.get("url") or "").endswith(PAGE + "#" + key):
                self.fail("S5", f"{where}: address {t.get('url')}")
            self._at_place("S5", where, t, need_h2_key=key)
            v.pg.keyboard.press("Tab")
            v.pg.wait_for_timeout(100)
            f = v.pg.evaluate(FOCUS_JS, key)
            if not f["ok"]:
                self.fail("S5", f"{where}: Tab went to {f['what']} (section {f.get('sec')})")
        finally:
            self.done("S5", v, where=where)

    def _s5_seq(self, br, bname, w, h):
        where = f"{bname} {w} back/forward"
        v = self.view(br, w=w, h=h)
        try:
            v.goto()
            pr = v.pg.locator("main nav.rl-areas a", has_text="Продажа")
            ar = v.pg.locator("main nav.rl-areas a", has_text="Аренда")
            if pr.count() != 1 or ar.count() != 1:
                self.fail("S5", f"{where}: area links missing")
                return
            pr.click()
            v.pg.wait_for_timeout(300)
            ar.scroll_into_view_if_needed()
            v.pg.wait_for_timeout(150)
            y_left = v.pg.evaluate("scrollY")         # the place the «Продажа» entry is left at
            ar.click()
            v.pg.wait_for_timeout(300)
            t2 = v.pg.evaluate(TARGET_JS, "arenda")
            if not t2.get("url", "").endswith("#arenda"):
                self.fail("S5", f"{where}: after «Аренда» the address is {t2.get('url')}")
            self._at_place("S5", where + " arenda", t2, need_h2_key="arenda")
            y2 = t2.get("sy")
            v.pg.go_back(wait_until="commit")
            v.pg.wait_for_timeout(400)
            b = v.pg.evaluate("({url: location.href, sy: scrollY})")
            # «the place» of the #prodazha entry: the browser either restores the scroll the entry was left at
            # (y_left) or scrolls to the fragment again (Chromium does the latter: debug run 08:01, y=2610 at 1440,
            # y=1683 at 390). The page has no history code, so both are the browser's own place; anything else is not.
            tb = v.pg.evaluate(TARGET_JS, "prodazha")
            at_heading = (not tb.get("missing") and tb["tag"] == "H2" and tb["hb"] - 1 <= tb["top"] <= tb["hb"] + PLACE_SLACK)
            if not b["url"].endswith("#prodazha") or not (abs(b["sy"] - y_left) <= Y_SLACK or at_heading):
                self.fail("S5", f"{where}: back gives {b['url']} y={b['sy']} (expected #prodazha at y={y_left} "
                                f"or at the «Продажа» heading)")
            v.pg.go_forward(wait_until="commit")
            v.pg.wait_for_timeout(400)
            f = v.pg.evaluate("({url: location.href, sy: scrollY})")
            if not f["url"].endswith("#arenda") or y2 is None or abs(f["sy"] - y2) > Y_SLACK:
                self.fail("S5", f"{where}: forward gives {f['url']} y={f['sy']} (expected #arenda y={y2})")
        finally:
            self.done("S5", v, where=where)

    # ---------------------------------------------------------------- S6
    def s6(self, br, bname, persisted_expected):
        for w, h in ((1440, 900), (390, 664)):
            for key in ("prodazha", "arenda", "uslugi"):
                self.safe("S6", f"{bname} {w} open #{key}", self._s6_open, br, bname, w, h, key, None)
        for key in ("prodazha", "arenda"):
            self.safe("S6", f"{bname} delayed #{key}", self._s6_open, br, bname, 1440, 900, key, DELAY_RE)
        for key in ("arenda", "uslugi"):     # uslugi: a static id that BASE_SHA has too (the browser's own behaviour)
            self.safe("S6", f"{bname} reload #{key}", self._s6_reload, br, bname, key)
        if persisted_expected is not None:
            self.safe("S6", f"{bname} leave and back", self._s6_back, br, bname, persisted_expected)
            return
        # WebKit: is the back/forward cache there at all? yes - the same rule as Chromium (persisted true, and a return
        # with the cache switched off for the page must give false); no - S6.webkit_bfcache=not_verified, the place is
        # still checked
        persisted = self.safe("S6", f"{bname} leave and back", self._s6_back, br, bname, None)
        if persisted is True:
            self.notes.append("S6.webkit_bfcache=available: persisted===true required and checked")
            say("S6.webkit_bfcache=available")
            self.safe("S6", f"{bname} leave and back without bfcache", self._s6_back, br, bname + " no-bfcache", False, True)
        else:
            self.notes.append(f"S6.webkit_bfcache=not_verified (pageshow.persisted={persisted}); the place of the return is checked")
            say("S6.webkit_bfcache=not_verified")

    def _s6_open(self, br, bname, w, h, key, delay):
        where = f"{bname} {w} {'delayed ' if delay else ''}#{key}"
        v = self.view(br, delay=delay, w=w, h=h)
        try:
            v.goto(PAGE + "#" + key, wait=400)
            t = v.pg.evaluate(TARGET_JS, key)
            need = key if key in ("prodazha", "arenda") else None
            if delay:
                if t is None or t.get("missing") or (need and not (t["tag"] == "H2" and t["section"] == key)):
                    self.fail("S6", f"{where}: no section heading {key}")
                elif not (t["hb"] - 1 <= t["top"] and t["bottom"] <= t["ih"]):
                    self.fail("S6", f"{where}: the section is not visible after load (top={t['top']:.0f}, viewport={t['ih']})")
            else:
                self._at_place("S6", where, t, need_h2_key=need)
        finally:
            self.done("S6", v, where=where)

    def _s6_reload(self, br, bname, key="arenda"):
        where = f"{bname} reload #{key} after a manual scroll"
        v = self.view(br)
        try:
            v.goto(PAGE + "#" + key, wait=400)
            y_frag = v.pg.evaluate("scrollY")
            v.pg.mouse.move(700, 450)
            v.pg.mouse.wheel(0, -500)
            v.pg.wait_for_timeout(500)
            y0 = v.pg.evaluate("scrollY")
            v.pg.reload(wait_until="load")
            v.pg.wait_for_timeout(600)
            y1 = v.pg.evaluate("scrollY")
            n = v.pg.evaluate("window.__avSiv")
            if n:
                self.fail("S6", f"{where}: the page called scrollIntoView {n} time(s) on reload")
            # WebKit itself scrolls to the URL fragment on reload (measured 2026-12-02 on RED_BASE_SHA with #uslugi:
            # y=1739 -> 2239, the page code never ran a scroll there; debug-runs/*-base-debug-S6.txt). That is the
            # browser, not the page: in WebKit the page is held to «no scrollIntoView on reload» (the counter above,
            # this is what catches M10) and to «the position is either kept or the browser's own fragment place».
            # Chromium keeps the strict «position kept» rule.
            if bname == "webkit" and not n and abs(y1 - y0) > Y_SLACK and abs(y1 - y_frag) <= Y_SLACK:
                self.notes.append(f"S6.webkit_reload=native_fragment_scroll #{key} (y {y0}->{y1}, the fragment place "
                                  f"{y_frag}; same as RED_BASE_SHA #uslugi; no page scroll call)")
            elif abs(y1 - y0) > Y_SLACK:
                nt = v.pg.evaluate("""() => { const e = performance.getEntriesByType('navigation')[0];
                    return {nav2: e ? e.type : null, nav1: performance.navigation ? performance.navigation.type : null}; }""")
                self.fail("S6", f"{where}: y={y0} before the reload, y={y1} after (navigation type {nt})")
        finally:
            self.done("S6", v, where=where)

    def _s6_back(self, br, bname, persisted_expected, nobf=False):
        """persisted_expected: True/False - required; None - only measured (WebKit probe), returned to the caller."""
        where = f"{bname} leave and back"
        v = self.view(br, no_store={"rieltor/index.html"} if nobf else None, nobf=nobf)
        persisted = None
        bf_why: list[str] = []
        if bname.startswith("chromium"):           # why Chromium did not use the back/forward cache, if it did not
            cdp = v.ctx.new_cdp_session(v.pg)
            cdp.on("Page.backForwardCacheNotUsed",
                   lambda e: bf_why.extend(f"{r.get('reason')}({r.get('type')})" for r in e.get("notRestoredExplanations", [])))
            cdp.send("Page.enable")
        try:
            v.goto(PAGE + "#arenda", wait=400)
            v.pg.mouse.move(700, 450)
            v.pg.mouse.wheel(0, -300)
            v.pg.wait_for_timeout(500)
            y0 = v.pg.evaluate("scrollY")
            n0 = len(v.rec.pageshow)
            v.pg.goto(self.site.origin + "/privacy.html", wait_until="load")
            v.pg.wait_for_timeout(300)
            v.pg.go_back(wait_until="commit")
            v.pg.wait_for_timeout(1200)
            st = v.pg.evaluate("({url: location.href, sy: scrollY, siv: window.__avSiv})")
            ps = v.rec.pageshow[n0:]
            persisted = ps[-1] if ps else None
            if persisted is False and st["siv"]:      # a new document of «back»: no own scroll there
                self.fail("S6", f"{where}: the page called scrollIntoView {st['siv']} time(s) on «back»")
            if not st["url"].endswith(PAGE + "#arenda"):
                self.fail("S6", f"{where}: back gives {st['url']}")
            if abs(st["sy"] - y0) > Y_SLACK:
                self.fail("S6", f"{where}: y={y0} before leaving, y={st['sy']} after back (persisted={persisted})")
            if persisted_expected is not None and persisted is not persisted_expected:
                self.fail("S6", f"{where}: pageshow.persisted={persisted}, expected {persisted_expected}"
                                + (f"; bfcache not used: {', '.join(bf_why[:6])}" if bf_why else ""))
        finally:
            self.done("S6", v, where=where)
        return persisted

    # ---------------------------------------------------------------- S7
    def s7(self, br):
        for name in ("nojs", "s7-cat404", "s7-syntax", "s7-empty", "s7-broken"):
            self.safe("S7", name, self._s7_one, br, name)

    def _s7_one(self, br, name):
        js = name != "nojs"
        v = self.view(br, files=self.t.files(None if name == "nojs" else name), js=js)
        try:
            v.goto()
            g = v.pg.evaluate(GRID_JS)
            fb = v.pg.evaluate(FALLBACK_JS)
            if g["build"] != "fallback":
                self.fail("S7", f"{name}: data-build={g['build']!r}")
            if g["dup"]:
                self.fail("S7", f"{name}: repeated ids {sorted(set(g['dup']))}")
            if not fb or fb["h"] <= 0:
                self.fail("S7", f"{name}: the static list is not shown")
            else:
                want = {i for k, i, _ in open_items(self.t.cat) if k == "service"}
                got = {b["id"] for b in fb["bots"] if b["vis"] and b["href"] == BOT + "usl-" + b["id"]}
                if not want or got != want:
                    self.fail("S7", f"{name}: bot links {sorted(got)} != open services {sorted(want)}")
            for key, title, _ in AREAS:
                link = v.pg.locator("main nav.rl-areas a", has_text=title)
                if link.count() != 1:
                    self.fail("S7", f"{name}: no area link «{title}»")
                    continue
                v.pg.evaluate("window.scrollTo(0, 0)")
                v.pg.wait_for_timeout(100)
                link.click()
                v.pg.wait_for_timeout(300)
                t = v.pg.evaluate(TARGET_JS, key)
                f2 = v.pg.evaluate(FALLBACK_JS)
                if t.get("missing") or not t.get("anchor"):
                    self.fail("S7", f"{name}: #{key} is not the static anchor")
                    continue
                if not f2 or not (f2["hb"] - 1 <= f2["top"] <= f2["hb"] + PLACE_SLACK + 20):
                    self.fail("S7", f"{name}: «{title}» does not lead to the start of the list (list top={f2 and round(f2['top'])})")
        finally:
            self.done("S7", v, allow_errors=name in ("s7-cat404", "s7-syntax"), where=name)

    # ---------------------------------------------------------------- S8
    def s8_capture(self, br, files, kind, sid) -> dict:
        v = self.view(br, files=files, mock=True)
        out: dict = {}
        try:
            v.goto()
            card = v.pg.locator(f'#uslugi-tiles > [data-uslugi-id="{sid}"][data-kind="{kind}"]')
            if card.count() != 1:
                return {"error": f"{card.count()} cards {kind}:{sid}"}
            out["price"] = card.locator(".rl-price").first.text_content()
            card.locator("button.rl-btn-pay").click()
            v.pg.wait_for_timeout(150)
            form = card.locator(".rl-pay")
            form.locator("button[type=submit]").click()
            v.pg.wait_for_timeout(200)
            err = card.locator(".rl-pay-err")
            out["empty_err"] = err.inner_text() if err.is_visible() else None
            out["empty_calls"] = v.pg.evaluate("window.__calls.length")
            card.locator(".rl-pay-email").fill("realtor@example.com")
            card.locator(".rl-pay-check").check()
            form.locator("button[type=submit]").click()
            v.pg.wait_for_function("window.__calls.length >= 1", timeout=5000)
            v.pg.wait_for_timeout(300)
            out["err1"] = err.inner_text() if err.is_visible() else None
            out["n1"] = v.pg.evaluate("window.__calls.length")
            card.locator(".rl-pay-promo").fill("PROMO 7")
            form.locator("button[type=submit]").click()
            v.pg.wait_for_function("window.__calls.length >= 2", timeout=5000)
            v.pg.wait_for_timeout(300)
            calls = v.pg.evaluate("window.__calls")
            out["n2"] = len(calls)
            norm = []
            for c in calls:
                h = dict(c["headers"])
                key = h.get("Idempotency-Key", "")
                if re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", key or ""):
                    h["Idempotency-Key"] = "<uuid>"
                try:
                    body = json.loads(c["body"]) if c["body"] is not None else None
                except ValueError:
                    body = c["body"]
                norm.append({"url": c["url"], "method": c["method"], "headers": h, "body": body})
            out["calls"] = norm
        finally:
            self.done("S8", v, where=f"{kind}:{sid}")
        return out

    def s8_compare(self, cid, where, got: dict, ref: dict, sid, price):
        if "error" in got:
            self.fail(cid, f"{where} {sid}: {got['error']}")
            return
        if got.get("price") != price:
            self.fail(cid, f"{where} {sid}: card price {got.get('price')!r} != catalog {price!r}")
        if got.get("empty_calls") != 0 or got.get("empty_err") is None:
            self.fail(cid, f"{where} {sid}: an empty e-mail gave calls={got.get('empty_calls')} error={got.get('empty_err')!r}")
        if got.get("n1") != 1 or got.get("n2") != 2:
            self.fail(cid, f"{where} {sid}: calls after the submits {got.get('n1')}, {got.get('n2')} (expected 1, 2)")
        for c in got.get("calls") or []:
            if not isinstance(c["body"], dict) or c["body"].get("service") != sid:
                self.fail(cid, f"{where} {sid}: the body names {c['body'] if not isinstance(c['body'], dict) else c['body'].get('service')!r}")
            if c["headers"].get("Idempotency-Key") != "<uuid>":
                self.fail(cid, f"{where} {sid}: Idempotency-Key is not a UUID")
        for k in ("price", "empty_err", "empty_calls", "err1", "n1", "n2", "calls"):
            if got.get(k) != ref.get(k):
                self.fail(cid, f"{where} {sid}: {k} differs from BASE_SHA: {str(got.get(k))[:160]} != {str(ref.get(k))[:160]}")

    def base_capture(self, br, kind, sid):
        if (kind, sid) not in self.base_s8:
            self.base_s8[(kind, sid)] = self.s8_capture(br, self.base.served, kind, sid)
        return self.base_s8[(kind, sid)]

    def s8(self, br):
        items = open_items(self.t.cat)
        if not items:
            self.fail("S8", "the catalog has no open service")
        for kind, sid, price in items:
            ref = self.safe("S8", f"BASE {sid}", self.base_capture, br, kind, sid)
            got = self.safe("S8", f"release {sid}", self.s8_capture, br, self.t.served, kind, sid)
            if ref is None or got is None:
                continue
            if "error" in ref:
                self.fail("S8", f"BASE {sid}: {ref['error']}")
                continue
            self.s8_compare("S8", "release", got, ref, sid, price)

    # ---------------------------------------------------------------- S9
    def s9(self, br):
        for name in S9_VARIANTS:
            if name in self.t.variants:        # s9-yra-out: only while the catalog has yurproverka-arenda
                self.safe("S9", name, self._s9_one, br, name)

    def _s9_one(self, br, name):
        files = self.t.files(name)
        cat = parse_catalog(files["uslugi.catalog.js"].decode("utf-8"))
        v = self.view(br, files=files)
        try:
            v.goto()
            g = v.pg.evaluate(GRID_JS)
        finally:
            self.done("S9", v, where=name)
        seq = [(k["kind"], k["section"] if k["kind"] == "h" else (k["id"] if k["kind"] == "card" else None)) for k in g["kids"]]
        exp = expected_grid(cat)
        if seq != exp:
            self.fail("S9", f"{name}: grid {seq} != expected {exp}")
        for kind, i in built_order(cat):
            n = sum(1 for k in g["kids"] if k["kind"] == "card" and k["id"] == i and k["dkind"] == kind)
            if n != 1:
                self.fail("S9", f"{name}: card {kind}:{i} appears {n} times")
        if g["build"] != "ok":
            self.fail("S9", f"{name}: data-build={g['build']!r}")
        if g["dup"]:
            self.fail("S9", f"{name}: repeated ids {sorted(set(g['dup']))}")
        has_yra = any(s["id"] == STUB_ID for s in cat["services"])
        n_stub = sum(1 for k in g["kids"] if k["kind"] == "stub")
        if n_stub != (0 if has_yra else 1):
            self.fail("S9", f"{name}: {n_stub} stub(s) with yurproverka-arenda {'in' if has_yra else 'not in'} the catalog")
        for k in g["kids"]:
            # the stub of the catalogs without the service: its title, the label «скоро» and nothing else (the page
            # of CATALOG_SHA has the service and no stub, so this is where the stub is held to its rules)
            if k["kind"] == "stub" and not (
                    k["title"] == STUB_TITLE and k["soon"] == "скоро" and not k["id"] and not k["links"]
                    and not k["buttons"] and not k["price"] and "₽" not in (k["text"] or "")
                    and re.sub(r"\s+", " ", k["text"]).strip() in (f"скоро {STUB_TITLE}", f"{STUB_TITLE} скоро")):
                self.fail("S9", f"{name}: the stub is not a bare «скоро» card: title={k['title']!r} label={k['soon']!r} "
                                f"id={k['id']!r} links={k['links']} buttons={k['buttons']} price={k['price']!r}")
        if name == "s9-open-sub-bundle":
            first = g["kids"][0] if g["kids"] else {}
            if not (first.get("kind") == "card" and first.get("dkind") == "subscription"):
                self.fail("S9", f"{name}: the open subscription is not first")
            b = [k for k in g["kids"] if k["kind"] == "card" and k["dkind"] == "bundle"]
            if not b or not all(k["price"] and k["buttons"] for k in b):
                self.fail("S9", f"{name}: the open bundle has no price or button")

    # ---------------------------------------------------------------- S10
    def s10(self, br):
        for w in S10_WIDTHS:
            self.safe("S10", f"{w}px", self._s10_one, br, w)

    def _s10_one(self, br, w):
        v = self.view(br, w=w, h=800)
        try:
            v.goto()
            o = v.pg.evaluate("""() => ({sw: document.documentElement.scrollWidth, iw: innerWidth,
                wide: [...document.querySelectorAll('body *')].filter(e => { if (e.getBoundingClientRect().right <= innerWidth + 0.5) return false;
                    for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) {
                      if (getComputedStyle(a).overflowX !== 'visible') return false; }   // clipped by a scroll box
                    return true; })
                  .slice(-4).map(e => e.tagName.toLowerCase() + (e.className && e.className.baseVal === undefined ? '.' + String(e.className).trim().split(/\\s+/).join('.') : '')
                  + '@' + Math.round(e.getBoundingClientRect().right))})""")
            g = v.pg.evaluate(GRID_JS)
            a = v.pg.evaluate(AREAS_JS)
        finally:
            self.done("S10", v, where=f"{w}px")
        if o["sw"] > o["iw"]:
            self.fail("S10", f"{w}px: horizontal overflow scrollWidth={o['sw']}; wider than the screen: {o['wide']}")
        if len(a["links"]) != 2:
            self.fail("S10", f"{w}px: {len(a['links'])} area links")
        for x in a["links"]:
            if x["h"] < 88:
                self.fail("S10", f"{w}px: area «{x['title']}» is {x['h']:.0f} px high")
            if x["r"] > o["iw"] + 0.5 or x["l"] < -0.5:
                self.fail("S10", f"{w}px: area «{x['title']}» is outside the screen")
        cards = [k for k in g["kids"] if k["kind"] in ("card", "stub") and k["w"] > 0]
        heads = [k for k in g["kids"] if k["kind"] == "h"]
        if not cards:
            self.fail("S10", f"{w}px: no cards")
            return
        for hd in heads:
            if abs(hd["w"] - g["gw"]) > 1:
                self.fail("S10", f"{w}px: heading «{hd['title']}» is {hd['w']:.0f} px of the grid {g['gw']:.0f}")
        xs = sorted({round(k["x"]) for k in cards if k["w"] < g["gw"] - 2})
        if w <= 767:
            if len({round(k["x"]) for k in cards}) != 1:
                self.fail("S10", f"{w}px: not one column, x={sorted({round(k['x']) for k in cards})}")
        elif len(xs) != 2:
            self.fail("S10", f"{w}px: not two columns, x={xs}")

    # ---------------------------------------------------------------- S11
    def s11(self, br):
        for cid in closed_ids(self.t.cat):
            for q in (f"?service={cid}", f"?start=usl-{cid}", f"#usl-{cid}", f"#{cid}"):
                self.safe("S11", q, self._s11_one, br, cid, q)

    def _s11_one(self, br, cid, q):
        v = self.view(br)
        try:
            v.goto(PAGE + q)
            g = v.pg.evaluate(GRID_JS)
        finally:
            self.done("S11", v, where=q)
        if g["pay"]:
            self.fail("S11", f"{q}: a pay form is open")
        if cid == STUB_ID:
            mine = [k for k in g["kids"] if k["kind"] == "stub" or k["id"] == STUB_ID]
        else:
            mine = [k for k in g["kids"] if k["kind"] == "card" and k["id"] == cid]
        if not mine:
            self.fail("S11", f"{q}: the card {cid} is missing")
        for k in mine:
            if k["links"] or k["buttons"] or k["price"] or "₽" in (k["text"] or ""):
                self.fail("S11", f"{q}: the closed card {cid} has links={k['links']} buttons={k['buttons']} price={k['price']!r}")

    # ---------------------------------------------------------------- S12
    def s12(self, br):
        for name in sorted(n for n in self.t.variants if n.startswith("s12-")):
            self.safe("S12", name, self._s12_one, br, name)

    def _s12_one(self, br, name):
        v = self.view(br, files=self.t.files(name))
        try:
            v.goto()
            n = v.pg.evaluate("document.querySelectorAll('#uslugi-tiles [data-uslugi-id]').length")
            want = len(built_order(self.t.cat))
            if n != want:
                self.fail("S12", f"{name}: {n} cards (expected {want})")
            items = open_items(self.t.cat)
            if items:
                kind, sid, _ = items[0]
                card = v.pg.locator(f'#uslugi-tiles [data-uslugi-id="{sid}"][data-kind="{kind}"]')
                if card.count() != 1:
                    self.fail("S12", f"{name}: no card {sid}")
                else:
                    card.locator("button.rl-btn-pay").click()
                    v.pg.wait_for_timeout(200)
                    if card.locator(".rl-pay .rl-pay-email").count() != 1:
                        self.fail("S12", f"{name}: the pay form did not open")
            links = v.pg.locator("main nav.rl-areas a")
            for i in range(links.count()):
                href = links.nth(i).get_attribute("href") or ""
                if not href.startswith("#"):
                    self.fail("S12", f"{name}: area link {href!r}")
                    continue
                key = href[1:]
                v.pg.evaluate("window.scrollTo(0, 0)")
                v.pg.wait_for_timeout(100)
                links.nth(i).click()
                v.pg.wait_for_timeout(300)
                t = v.pg.evaluate(TARGET_JS, key)
                if t.get("missing"):
                    self.fail("S12", f"{name}: {href} leads nowhere")
                    continue
                is_section = t["tag"] == "H2" and t["section"] == key
                if not (is_section or t.get("anchor")):
                    self.fail("S12", f"{name}: {href} leads to {t['tag']}")
                if not (t["hb"] - 1 <= t["top"] <= t["hb"] + PLACE_SLACK):
                    self.fail("S12", f"{name}: {href} target top={t['top']:.0f} (header {t['hb']:.0f})")
        finally:
            self.done("S12", v, allow_errors=self.allow_s12_errors, where=name)

    allow_s12_errors = False

    # ---------------------------------------------------------------- S13
    def s13(self, br):
        for name, (_f, _i, build, code, hsh) in S13_FAULTS.items():
            vname = "s13-" + name
            if vname in self.t.missing:
                self.ran.add("S13")
                self.fail("S13", f"{name}: {self.t.missing[vname]}")
                continue
            self.safe("S13", name, self._s13_one, br, name, vname, build, code, hsh)

    def _s13_one(self, br, name, vname, build, code, hsh):
        files = self.t.files(vname)
        v = self.view(br, files=files)
        try:
            v.goto(PAGE + hsh)
            g = v.pg.evaluate(GRID_JS)
            warns = list(v.rec.warnings)
        finally:
            self.done("S13", v, where=name)
        if g["build"] != build:
            self.fail("S13", f"{name}: data-build={g['build']!r}, expected {build!r}")
        if f"rieltor-sections: {code}" not in warns:
            self.fail("S13", f"{name}: no console code «rieltor-sections: {code}» (got {warns[:3]})")
        if g["dup"]:
            self.fail("S13", f"{name}: repeated ids {sorted(set(g['dup']))}")
        built = built_order(self.t.cat)
        if build == "fallback":
            if g["kids"] or not g["fallback"]:
                self.fail("S13", f"{name}: {len(g['kids'])} grid children, static list {g['fallback']}")
            return
        cards = [(k["dkind"], k["id"]) for k in g["kids"] if k["kind"] == "card"]
        if sorted(cards) != sorted(built) or len(cards) != len(set(cards)):
            self.fail("S13", f"{name}: cards {cards} != the catalog")
        if g["fallback"]:
            self.fail("S13", f"{name}: the static list stayed")
        if build == "flat":
            if [c for c in cards] != built or any(k["kind"] != "card" for k in g["kids"]):
                self.fail("S13", f"{name}: not the flat grid of build(): {[(k['kind'], k['id']) for k in g['kids']]}")
            if sorted(g["anchors"]) != ["arenda", "prodazha"]:
                self.fail("S13", f"{name}: static anchors {g['anchors']}")
        for kind, sid, price in open_items(self.t.cat):
            ref = self.safe("S13", f"BASE {sid}", self.base_capture, br, kind, sid)
            got = self.safe("S13", f"{name} {sid}", self.s8_capture, br, files, kind, sid)
            if ref is None or got is None:
                continue
            self.s8_compare("S13", name, got, ref, sid, price)

    # ---------------------------------------------------------------- phases
    def browser_phase(self, kind: str):
        check_window(f"the {kind} set")
        br = self.launch(kind)
        try:
            self.control(br, kind)
            reps = self.repeat
            if self.wants("S1"):
                self.s1(br, kind)
            if kind == "chromium":
                if self.wants("S2") or self.wants("S3") or self.wants("S4"):
                    self.safe("S3", "page", self.s234, br)
            for i in range(reps):
                if self.wants("S5"):
                    self.s5(br, kind)
                if self.wants("S6"):
                    self.s6(br, kind, False if kind == "chromium" else None)
                if reps > 1:
                    say(f"  .. {kind} S5/S6 round {i + 1}/{reps}: failed so far {[c for c in ('S5', 'S6') if self.fails[c]]}")
            if kind == "chromium":
                for cid, fn in (("S7", self.s7), ("S8", self.s8), ("S9", self.s9), ("S10", self.s10), ("S11", self.s11),
                                ("S12", self.s12), ("S13", self.s13)):
                    if self.wants(cid):
                        fn(br)
        finally:
            br.close()

    def bfcache_phase(self):
        check_window("the chromium-bfcache set")
        br = self.launch("chromium", bfcache=True)
        try:
            self.control(br, "chromium-bfcache")
            for _ in range(self.repeat):
                self.safe("S6", "chromium-bfcache leave and back", self._s6_back, br, "chromium-bfcache", True)
        finally:
            br.close()

    def browsers(self):
        if not any(self.wants(c) for c in BROWSER_CHECKS):
            return
        self.browser_phase("chromium")
        if self.wants("S6"):
            self.bfcache_phase()
        if self.webkit and any(self.wants(c) for c in ("S1", "S5", "S6")):
            self.browser_phase("webkit")


# ================================================================================================ S14 (static)
# assets/spasibo.js has exactly two allowed bodies: byte-equal to BASE_SHA, or the git blob of ea55966 - the fallback
# bind code of a service order on «Спасибо» (DKP p. 1, 03.12). Any other change of this file is a fail.
SPASIBO_EA55966_BLOB = "ced90dcb340e02d6a1a91bb3d26b96572a714078"
# rieltor.js before `var frag;` has one allowed change against BASE_SHA: the demo map DEMO_KEY gives the two rent services
# their demos (TZ-OKNO-DEMO-ARENDA-2026-12-03). The new map is put back to the BASE line before the byte compare.
DEMO_KEY_BASE = (b"  var DEMO_KEY = { 'spravka-cena': 'spravka', 'yurproverka': 'yur', 'foto-plan': 'foto', 'dkp': 'dkp', "
                 b"'predv-dkp': 'pdkp', 'invest-podbor': 'invest' };\n")
DEMO_KEY_RENT = (b"  var DEMO_KEY = { 'spravka-cena': 'spravka', 'yurproverka': 'yur', 'foto-plan': 'foto', 'dkp': 'dkp', "
                 b"'predv-dkp': 'pdkp',\n                   'yurproverka-arenda': 'yurar', 'arenda': 'arenda', "
                 b"'invest-podbor': 'invest' };\n")
# M6 (2026-12-04): the subscription copy and the MAX link are the only extra allowed bytes before `var frag;`.
# Put them back before the byte compare so the pay form stays frozen.
M6_JS_RESTORE = (
    (b"  var SUB_ABOUT = '\xd0\xa0\xd0\xb0\xd0\xb7\xd0\xbe\xd0\xb2\xd0\xb0\xd1\x8f \xd0\xbd\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb0 \xd0\xbd\xd0\xb0 \xd0\xb2\xd0\xb0\xd1\x88 \xd0\xba\xd0\xbe\xd0\xbc\xd0\xbf\xd1\x8c\xd1\x8e\xd1\x82\xd0\xb5\xd1\x80: \xd0\xbd\xd0\xb0\xd0\xb2\xd1\x8b\xd0\xba\xd0\xb8 \xd1\x80\xd0\xb8\xd1\x8d\xd0\xbb\xd1\x82\xd0\xbe\xd1\x80\xd0\xb0 \xd1\x83\xd0\xb6\xd0\xb5 \xd0\xb2\xd0\xbd\xd1\x83\xd1\x82\xd1\x80\xd0\xb8, \xd0\xbf\xd0\xbe\xd0\xbc\xd0\xbe\xd1\x89\xd0\xbd\xd0\xb8\xd0\xba \xd1\x80\xd0\xb0\xd0\xb1\xd0\xbe\xd1\x82\xd0\xb0\xd0\xb5\xd1\x82 \xd1\x81 \xd0\xb2\xd0\xb0\xd1\x88\xd0\xb8\xd0\xbc\xd0\xb8 \xd0\xbf\xd0\xb0\xd0\xbf\xd0\xba\xd0\xb0\xd0\xbc\xd0\xb8. \xd0\x9f\xd0\xbe\xd0\xb4\xd0\xbf\xd0\xb8\xd1\x81\xd0\xba\xd1\x83 \xd0\xbd\xd0\xb0 \xd0\xbc\xd0\xbe\xd0\xb4\xd0\xb5\xd0\xbb\xd1\x8c \xd0\xbe\xd1\x84\xd0\xbe\xd1\x80\xd0\xbc\xd0\xbb\xd1\x8f\xd0\xb5\xd1\x82\xd0\xb5 \xd1\x81\xd0\xb0\xd0\xbc\xd0\xb8. \xd0\x97\xd0\xb0\xd1\x8f\xd0\xb2\xd0\xba\xd0\xb0 \xe2\x80\x94 \xd0\xb2 \xd0\xbc\xd0\xb5\xd1\x81\xd1\x81\xd0\xb5\xd0\xbd\xd0\xb4\xd0\xb6\xd0\xb5\xd1\x80\xd0\xb5 MAX.';\n",
     b"  var SUB_ABOUT = '\xd0\x90\xd0\xb3\xd0\xb5\xd0\xbd\xd1\x82 \xd1\x80\xd0\xb0\xd0\xb1\xd0\xbe\xd1\x82\xd0\xb0\xd0\xb5\xd1\x82 \xd0\xbd\xd0\xb0 \xd0\xba\xd0\xb8\xd1\x82\xd0\xb0\xd0\xb9\xd1\x81\xd0\xba\xd0\xbe\xd0\xb9 \xd0\xbc\xd0\xbe\xd0\xb4\xd0\xb5\xd0\xbb\xd0\xb8 GLM: \xd1\x81\xd1\x82\xd0\xb0\xd0\xb2\xd0\xb8\xd1\x82\xd1\x81\xd1\x8f \xd0\xbd\xd0\xb0 \xd0\xb2\xd0\xb0\xd1\x88 \xd0\xba\xd0\xbe\xd0\xbc\xd0\xbf\xd1\x8c\xd1\x8e\xd1\x82\xd0\xb5\xd1\x80 \xd1\x81\xd0\xb0\xd0\xbc \xd0\xbf\xd0\xbe\xd1\x81\xd0\xbb\xd0\xb5 \xd0\xbe\xd0\xbf\xd0\xbb\xd0\xb0\xd1\x82\xd1\x8b, \xd1\x80\xd0\xb0\xd0\xb1\xd0\xbe\xd1\x82\xd0\xb0\xd0\xb5\xd1\x82 \xd1\x81 \xd0\xb2\xd0\xb0\xd1\x88\xd0\xb8\xd0\xbc\xd0\xb8 \xd0\xbf\xd0\xb0\xd0\xbf\xd0\xba\xd0\xb0\xd0\xbc\xd0\xb8 \xd0\xba\xd0\xbb\xd0\xb8\xd0\xb5\xd0\xbd\xd1\x82\xd0\xbe\xd0\xb2 \xd0\xb8 \xd0\xbf\xd0\xbe\xd0\xbd\xd0\xb8\xd0\xbc\xd0\xb0\xd0\xb5\xd1\x82 \xd0\xbe\xd0\xb1\xd1\x8b\xd1\x87\xd0\xbd\xd1\x8b\xd0\xb5 \xd0\xbf\xd1\x80\xd0\xbe\xd1\x81\xd1\x8c\xd0\xb1\xd1\x8b \xd1\x81\xd0\xb2\xd0\xbe\xd0\xb8\xd0\xbc\xd0\xb8 \xd1\x81\xd0\xbb\xd0\xbe\xd0\xb2\xd0\xb0\xd0\xbc\xd0\xb8.';\n"),
    (b"  var SUB_LIMITS = '\xd0\x9f\xd1\x80\xd0\xbe\xd0\xb1\xd0\xbd\xd0\xbe\xd0\xb3\xd0\xbe \xd0\xbf\xd0\xb5\xd1\x80\xd0\xb8\xd0\xbe\xd0\xb4\xd0\xb0 \xd0\xbd\xd0\xb5\xd1\x82. \xd0\x9f\xd0\xbe\xd0\xbc\xd0\xbe\xd1\x89\xd0\xbd\xd0\xb8\xd0\xba \xd0\xbd\xd0\xb5 \xd0\xb7\xd0\xb0\xd0\xbc\xd0\xb5\xd0\xbd\xd1\x8f\xd0\xb5\xd1\x82 \xd1\x8e\xd1\x80\xd0\xb8\xd1\x81\xd1\x82\xd0\xb0 \xd0\xb8 \xd0\xbe\xd1\x86\xd0\xb5\xd0\xbd\xd1\x89\xd0\xb8\xd0\xba\xd0\xb0.';\n",
     b"  var SUB_LIMITS = '\xd0\x94\xd0\xbe 30 \xd0\xb7\xd0\xb0\xd0\xba\xd0\xb0\xd0\xb7\xd0\xbe\xd0\xb2 \xd0\xb2 \xd0\xbc\xd0\xb5\xd1\x81\xd1\x8f\xd1\x86. \xd0\x9f\xd1\x80\xd0\xbe\xd0\xb1\xd0\xbd\xd0\xbe\xd0\xb3\xd0\xbe \xd0\xbf\xd0\xb5\xd1\x80\xd0\xb8\xd0\xbe\xd0\xb4\xd0\xb0 \xd0\xbd\xd0\xb5\xd1\x82. \xd0\x9f\xd0\xbe\xd0\xbc\xd0\xbe\xd1\x89\xd0\xbd\xd0\xb8\xd0\xba \xd0\xbd\xd0\xb5 \xd0\xb7\xd0\xb0\xd0\xbc\xd0\xb5\xd0\xbd\xd1\x8f\xd0\xb5\xd1\x82 \xd1\x8e\xd1\x80\xd0\xb8\xd1\x81\xd1\x82\xd0\xb0 \xd0\xb8 \xd0\xbe\xd1\x86\xd0\xb5\xd0\xbd\xd1\x89\xd0\xb8\xd0\xba\xd0\xb0.';\n"),
    (b"  var SUB_BTN = '\xd0\x9e\xd1\x81\xd1\x82\xd0\xb0\xd0\xb2\xd0\xb8\xd1\x82\xd1\x8c \xd0\xb7\xd0\xb0\xd1\x8f\xd0\xb2\xd0\xba\xd1\x83';\n",
     b"  var SUB_BTN = '\xd0\x9f\xd0\xbe\xd0\xb4\xd0\xba\xd0\xbb\xd1\x8e\xd1\x87\xd0\xb8\xd1\x82\xd1\x8c';\n"),
    (b"  var SUB_PER_MONTH = '\xd1\x80\xd0\xb0\xd0\xb7\xd0\xbe\xd0\xb2\xd0\xb0\xd1\x8f \xd0\xbd\xd0\xb0\xd1\x81\xd1\x82\xd1\x80\xd0\xbe\xd0\xb9\xd0\xba\xd0\xb0';\n",
     b"  var SUB_PER_MONTH = '\xd0\xb2 \xd0\xbc\xd0\xb5\xd1\x81\xd1\x8f\xd1\x86';\n"),
    (b"    var rawUrl = typeof sub.url === 'string' ? sub.url : '';\n"
     b"    var subUrl = (rawUrl.charAt(0) === '/' || rawUrl.indexOf('https://max.ru/') === 0) ? rawUrl : '/#service-rieltor';\n",
     b"    var subUrl = typeof sub.url === 'string' && sub.url.charAt(0) === '/' ? sub.url : '/#service-rieltor';\n"),
    (b"      sa.setAttribute('href', subUrl);\n      if (subUrl.indexOf('https://') === 0) sa.rel = 'noopener';\n",
     b"      sa.setAttribute('href', subUrl);\n"),
)
M6_BOT = b"https://max.ru/id644404692540_3_bot?start=zayavka-rieltor"
# The closed tile (2026-12-04) keeps the same bytes as BASE once this line is put back.
# The short SUB_LIMITS line is already the first half of the M6 pair above.
SOON_JS_RESTORE = (
    ("  var SUB_ABOUT = 'Помощник ставится на ваш компьютер и работает с папками клиентов. Подключение пока не открыто.';\n".encode(),
     "  var SUB_ABOUT = 'Агент работает на китайской модели GLM: ставится на ваш компьютер сам после оплаты, работает с вашими папками клиентов и понимает обычные просьбы своими словами.';\n".encode()),
)


def _m6_restore_js(js: bytes) -> bytes:
    for new, old in SOON_JS_RESTORE + M6_JS_RESTORE:
        if new in js:
            js = js.replace(new, old, 1)
    return js


_BUILD_Q = re.compile(br"\?v=[0-9a-f]{12}")
_BUILD_META = re.compile(br'<meta name="build" content="[0-9a-f]{12}" />')


# Universal-agents site stream (2026-12-06): the shared footer text and the voice of the order page («мы» instead of «я») change
# the BASE page in exactly these two places; the old and the new wording are both put to one form before the compare.
_VOICE_PAIRS = (
    ("Если не напишете, свяжусь с вами сам".encode(), "Если не напишете, мы сами свяжемся с вами".encode()),
    ("Настройка рабочего помощника на компьютере и телефоне. Сервисы для строительных документов.".encode(),
     "Помощник-агент на компьютере, телефоне и в мессенджере MAX. Отдельный раздел: сервисы для документов стройки.".encode()),
)


def _norm_build(data: bytes) -> bytes:
    for old, new in _VOICE_PAIRS:
        data = data.replace(old, new)
    return _BUILD_META.sub(b'<meta name="build" content="BUILD" />', _BUILD_Q.sub(b"?v=BUILD", data))


def s14(src: dict[str, bytes], ref_file=base_file) -> list[str]:
    """`ref_file` gives the reference body of a path: BASE_SHA (default), or RED_BASE_SHA in the red run, where the
    served set is that commit itself."""
    bad = []
    mark = b"  var frag;\n"
    b_js, r_js = ref_file("rieltor/rieltor.js"), src.get("rieltor/rieltor.js", b"")
    if b_js.count(mark) != 1 or r_js.count(mark) != 1:
        bad.append(f"rieltor.js: the line `var frag;` occurs {r_js.count(mark)} times (BASE {b_js.count(mark)})")
    else:
        restored = _m6_restore_js(r_js).replace(DEMO_KEY_RENT, DEMO_KEY_BASE, 1)
        if restored[:restored.index(mark) + len(mark)] != b_js[:b_js.index(mark) + len(mark)]:
            bad.append("rieltor.js before `var frag;` differs from BASE_SHA")
    cat = src.get("uslugi.catalog.js", b"")
    if cat != ref_file("uslugi.catalog.js"):
        if CATALOG_SHA.encode() not in cat or b'"price_kop": 2500000' not in cat or M6_BOT not in cat:
            bad.append("uslugi.catalog.js differs from BASE_SHA and is not the M6 realtor setup catalog")
    # A chrome rebuild rewrites only the build id. The page body must stay the BASE page.
    if _norm_build(src.get("spasibo/index.html", b"")) != _norm_build(ref_file("spasibo/index.html")):
        bad.append("spasibo/index.html differs from BASE_SHA")
    s_js = src.get("assets/spasibo.js", b"")
    if s_js != ref_file("assets/spasibo.js") and blob_sha(s_js) != SPASIBO_EA55966_BLOB:
        bad.append("assets/spasibo.js is neither the BASE_SHA body nor the blob of ea55966 (DKP p. 1, 03.12)")
    mb, me = b"<!-- USLUGI:BEGIN -->", b"<!-- USLUGI:END -->"
    bh, rh = ref_file("rieltor/index.html"), src.get("rieltor/index.html", b"")
    if rh.count(mb) != 1 or rh.count(me) != 1:
        bad.append("rieltor/index.html: the USLUGI markers are missing")
    else:
        block = rh[rh.index(mb):rh.index(me) + len(me)]
        base_block = bh[bh.index(mb):bh.index(me) + len(me)]
        soon_sub = b'data-uslugi-id="setup-rieltor" data-enabled="0"'
        closed = CATALOG_SHA.encode() in block and soon_sub in block and b"uslugi-soon" in block
        opened = CATALOG_SHA.encode() in block and M6_BOT in block
        if block != base_block and not (closed or opened):
            bad.append("the USLUGI block of rieltor/index.html differs from BASE_SHA and is not the closed or M6 block")
    return bad


# ================================================================================================ mutants
class Mutant:
    def __init__(self, mid, title, rel, find, repl, target, red, why, errors_ok=False):
        self.mid, self.title, self.rel, self.find, self.repl = mid, title, rel, find, repl
        self.target, self.red, self.why, self.errors_ok = target, set(red), why, errors_ok


CSS_AREAS = ".rl-areas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}"
JS_AFTER = "  try { openedAt(); } catch (e) { say('scroll'); }\n"
JS_SECTIONS_BODY = """    var out = document.createDocumentFragment();
    p.top.forEach(function (t) { out.appendChild(t); });
    SECTIONS.forEach(function (s) {
      var list = p[s.key].slice();
      if (s.key === 'arenda' && p.stub) list.push(stubTile());
      if (!list.length) return;                     // an empty section gets no heading
      out.appendChild(sectionHeading(s));
      list.forEach(function (t) { out.appendChild(t); });
    });
    var got = 0;                                    // every tile of build() exactly once in the new fragment
    for (var c = out.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 1 && c.hasAttribute('data-uslugi-id')) got++;
    }
    if (got !== p.n) throw new Error('sections: ' + got + ' of ' + p.n + ' tiles');
    return out;
"""

# Each mutant: one exact replacement (found exactly once, otherwise code 2), its target check and the FULL set of checks
# that must turn red (every other check must stay green). The reasoning is written before any run; the mutants run in
# Chromium only by default (the WebKit halves of S1/S5/S6 are skipped), so the sets speak about Chromium.
MUTANTS = [
    Mutant("M01", "areas below the first screen", "rieltor/rieltor.css", CSS_AREAS,
           CSS_AREAS[:-1] + ";margin-top:110vh}", "S1", {"S1"},
           "The nav moves 110vh down: at scrollY=0 the areas are off the screen (S1). Playwright scrolls a link into "
           "view before clicking, so S5/S7/S12 still reach their targets; sizes and widths are unchanged (S10); the "
           "grid, the texts, the order and the static files do not change (S2-S4, S6, S8, S9, S11, S13, S14)."),
    Mutant("M02", "an area covered by another element", "rieltor/rieltor.css", CSS_AREAS,
           ".rl-areas{position:relative;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}"
           ".rl-areas::after{content:\"\";position:absolute;right:0;top:0;width:24px;height:24px}", "S1", {"S1"},
           "A 24x24 box over the top-right corner of «Аренда»: elementFromPoint at that corner returns the nav (S1). "
           "Clicks hit the centre, which stays free (S5, S7, S12 green); nothing else changes."),
    Mutant("M03", "«скоро» put back into the area text", "rieltor/index.html", "Договор, проверка, инвестподбор",
           "Инвестподбор. Договор и проверка – скоро", "S2", {"S2"},
           "Only the description of «Аренда» changes: S2 compares it with the fixed string. The area keeps two lines "
           "of text, so its height stays >= 88 px (S10); S1/S5/S7/S12 find the link by its title «Аренда»."),
    Mutant("M04", "no «Аренда» heading", "rieltor/rieltor.js", "      out.appendChild(sectionHeading(s));\n",
           "      if (s.key !== 'arenda') out.appendChild(sectionHeading(s));\n", "S3", {"S3", "S4", "S5", "S6", "S9", "S13"},
           "The grid loses h2[data-section=arenda]: S3 (sequence) and S4 (the section is not found) fail. moveIds() "
           "finds no heading, so #arenda stays the static anchor: the «Аренда» link and the direct open of #arenda do "
           "not reach a section heading (S5, S6). Every S9 catalog has a non-empty «Аренда» (S9). The S13 fault "
           "«heading» throws only when the «Аренда» heading is made, which no longer happens: data-build=ok instead "
           "of flat (S13). S12 accepts the start of the list, S7 runs without sections, S10 checks the headings that "
           "exist: green."),
    Mutant("M05", "h3 instead of h2", "rieltor/rieltor.js", "    var h = el('h2', 'rl-sec-h', s.title);\n",
           "    var h = el('h3', 'rl-sec-h', s.title);\n", "S3", {"S3", "S5", "S6"},
           "S3 checks the heading tags. moveIds() looks for h2[data-section]: none, so the ids stay on the static "
           "anchors and the links/direct opens land at the start of the list, not on a heading (S5, S6). S4 and S9 "
           "split by data-section, S10 measures .rl-sec-h width (full row), S12 accepts the start of the list, the "
           "S13 faults behave as before: green."),
    Mutant("M06", "a card lost after the insertion", "rieltor/rieltor.js", "  root.setAttribute('data-build', mode);\n",
           "  root.setAttribute('data-build', mode);\n  if (mode === 'ok') { var lost = root.querySelector('[data-uslugi-id=\"foto-plan\"]'); "
           "if (lost) lost.parentNode.removeChild(lost); }\n",
           "S3", {"S3", "S8", "S9", "S12", "S13"},
           "sections() itself now counts the tiles and turns a loss inside the regrouping into «flat», so the mutant "
           "drops foto-plan after the insertion, in the ok mode, where no page check sees it: S3 (sequence, count), S8 "
           "(its order form cannot be found), S9 (every fixed catalog but the empty-section one has foto-plan), S12 (the "
           "4 mixes with the new JS have 12 cards of 13), S13 (faults «ids» and «scroll» keep the ok mode and lose the card; "
           "in the flat faults the line runs but removes nothing, mode is not ok). "
           "S5 Tab lands on spravka-cena, S4/S11 do not involve foto-plan, S10 measures the remaining cards: green."),
    # M07a-M07c: since 6b3e328 the catalog of the page has yurproverka-arenda, so the release page builds no stub. The
    # stub is built by one served set only, the S9 catalog without the service (s9-yra-out), which holds it to its rules.
    Mutant("M07a", "a price on the stub", "rieltor/rieltor.js", "    t.appendChild(el('h3', 'rl-title', STUB_TITLE));\n",
           "    t.appendChild(el('h3', 'rl-title', STUB_TITLE));\n    t.appendChild(el('span', 'rl-price', '100 ₽'));\n",
           "S9", {"S9"},
           "The stub shows «100 ₽»: S9 (s9-yra-out: the stub must be a bare «скоро» card, without a price). The page of "
           "CATALOG_SHA has the service and no stub, so S3, S4 and S11 do not see it: green."),
    Mutant("M07b", "a link on the stub", "rieltor/rieltor.js", "    t.appendChild(el('h3', 'rl-title', STUB_TITLE));\n",
           "    t.appendChild(el('h3', 'rl-title', STUB_TITLE));\n    var ma = el('a', null, 'Заказать'); ma.href = '/rieltor/#arenda'; t.appendChild(ma);\n",
           "S9", {"S9"},
           "The stub gets a link: S9 (s9-yra-out counts the links of the stub, it is the last tile of «Аренда» there). "
           "The page of CATALOG_SHA has the service and no stub, so S3, S4, S5 and S11 do not see it: green."),
    Mutant("M07c", "a button on the stub", "rieltor/rieltor.js", "    t.appendChild(el('h3', 'rl-title', STUB_TITLE));\n",
           "    t.appendChild(el('h3', 'rl-title', STUB_TITLE));\n    var mb = el('button', 'rl-btn', 'Заказать'); mb.type = 'button'; t.appendChild(mb);\n",
           "S9", {"S9"},
           "The stub gets a button: S9 (s9-yra-out counts the buttons of the stub). The page of CATALOG_SHA has the "
           "service and no stub, so S3, S4, S5 and S11 do not see it: green."),
    Mutant("M08", "a link to the wrong section", "rieltor/index.html", '<a class="rl-area" href="#arenda">',
           '<a class="rl-area" href="#prodazha">', "S5", {"S5"},
           "«Аренда» leads to #prodazha: S5 checks the address and the section of the link named «Аренда». S1/S2/S10 "
           "look at boxes and texts; S7 and S12 only require the start of the list or a section; S6 opens the "
           "addresses directly: green."),
    Mutant("M09", "an own click handler that cancels the click", "rieltor/rieltor.js", JS_AFTER,
           JS_AFTER + "  document.addEventListener('click', function (ev) { var a = ev.target.closest && ev.target.closest('.rl-area'); "
           "if (!a) return; ev.preventDefault(); var h = document.getElementById(a.getAttribute('href').slice(1)); "
           "if (h) h.scrollIntoView(); });\n", "S5", {"S5"},
           "In the ok mode a click (and Enter, which fires click) is cancelled and scrolled by hand: the address keeps "
           "no hash (S5). S12 checks the place only, the handler is not installed in the fallback cases (S7)."),
    Mutant("M10", "scroll on reload", "rieltor/rieltor.js", "    if (navType() !== 'navigate') return;\n", "", "S6", {"S6"},
           "The heading is brought into view on reload and on a non-bfcache «back» too: S6 (reload after a manual "
           "scroll, leave and back without bfcache). Same-document back/forward (S5) does not run the script."),
    Mutant("M11", "no static anchors", "rieltor/index.html",
           '    <div class="rl-anchor" id="prodazha"></div>\n    <div class="rl-anchor" id="arenda"></div>\n', "",
           "S7", {"S7", "S12", "S13"},
           "Without anchors the links of the fallback cases lead nowhere (S7) and so do the links of the new HTML with "
           "the old JS (S12). In the flat mode the static anchors must stay (S13 faults «plan» and «heading» check "
           "g['anchors'] == [arenda, prodazha]); the mutant removes them, so S13 is red too (added after the "
           "independent review cand1, B1). With the new JS in the ok mode the headings still get the ids (S3, S5, S6 "
           "green); S9 does not follow links."),
    Mutant("M12", "id=\"uslugi\" removed", "rieltor/index.html", '<section class="band paper" id="uslugi">',
           '<section class="band paper">', "S6", {"S6"},
           "Only the direct open of #uslugi depends on it (S6)."),
    Mutant("M13", "two columns on the phone", "rieltor/rieltor.css", "  .rl-grid{grid-template-columns:1fr}",
           "  .rl-grid{grid-template-columns:repeat(2,minmax(0,1fr))}", "S10", {"S10"},
           "Up to 767 px the cards sit in two columns (S10). The areas and the headings (grid-column 1/-1) keep their "
           "place, so S1/S5/S6 do not change."),
    Mutant("M14", "another id in the order body", "rieltor/rieltor.js", "  root.setAttribute('data-build', mode);\n",
           "  root.setAttribute('data-build', mode);\n  (function (f0) { window.fetch = function (u, o) { if (o && typeof o.body === 'string') "
           "o = Object.assign({}, o, { body: o.body.replace('\"service\":\"dkp\"', '\"service\":\"predv-dkp\"') }); "
           "return f0.call(window, u, o); }; })(window.fetch);\n", "S8", {"S8", "S13"},
           "The order of dkp goes out with service=predv-dkp in the ok and flat modes: S8, and S8 inside S13 (plan, "
           "heading, ids, scroll faults all pass this line). Without a submit nothing changes."),
    Mutant("M15", "the stub with the service in the catalog", "rieltor/rieltor.js",
           "      if (node.getAttribute('data-uslugi-id') === STUB_ID) p.stub = false;\n", "", "S3", {"S3", "S4", "S9"},
           "The stub stays even when yurproverka-arenda is in the catalog. Since 6b3e328 the catalog of the page has the "
           "service, so the stub now ends «Аренда» on the release (S3: the sequence; S4: a fourth tile in the section) "
           "and in every S9 catalog but s9-yra-out, where it belongs (S9). The stub has no data-uslugi-id and adds no "
           "card: S8, S12, S13 are green; S11 has the stub id among its closed ids only while the service is not open."),
    Mutant("M16", "an area wider than the screen", "rieltor/rieltor.css", ".rl-anchor{height:0}",
           ".rl-anchor{height:0}\n@media (max-width:340px){.rl-areas{width:400px}}", "S10", {"S10"},
           "At 320 px the nav is 400 px wide: horizontal overflow and an area outside the screen (S10). S1 starts at "
           "360 px, so it does not see it."),
    Mutant("M17", "a price on a closed card", "rieltor/rieltor.js", JS_AFTER,
           JS_AFTER + "  if (/[?&]service=/.test(window.location.search)) { [].forEach.call(root.querySelectorAll('[data-enabled=\"0\"]'), "
           "function (t) { t.appendChild(el('span', 'rl-price', '50 ₽')); }); }\n", "S11", {"S11"},
           "Only an address with ?service= adds a price to the closed cards: S11 is the only check that opens such an address."),
    Mutant("M18", "the nav is required", "rieltor/rieltor.js",
           "  try { frag = build(); } catch (e) { say('build'); return; }\n",
           "  document.querySelector('.rl-areas').setAttribute('data-ready', '1');\n"
           "  try { frag = build(); } catch (e) { say('build'); return; }\n", "S12", {"S12"},
           "With the old HTML (no nav) the new JS throws before the grid: no cards in the 2 of the 8 S12 mixes with "
           "the old HTML and the new JS (old or new CSS) (S12). The TypeError is expected only there: errors_ok lifts "
           "the error ban of S12 alone (allow_s12_errors), an error in any other check is still a stray error, code 2. "
           "Every other check serves the new HTML.", errors_ok=True),
    Mutant("M19", "no switch to flat", "rieltor/rieltor.js",
           "    mode = 'flat';\n    say('flat');\n    try { frag = build(); } catch (e2) { say('build'); return; }\n",
           "    say('flat');\n    return;\n", "S13", {"S13"},
           "A failure of the sections leaves the static list instead of the flat grid: only the S13 faults «plan» and "
           "«heading» make the sections fail."),
    Mutant("M20", "a partial insertion of the grid", "rieltor/rieltor.js", JS_SECTIONS_BODY,
           JS_SECTIONS_BODY.replace("var out = document.createDocumentFragment();", "var out = root;")
           .replace("    return out;\n", "    return document.createDocumentFragment();\n"), "S13", {"S13"},
           "The sections are written straight into the grid; when the «Аренда» heading fails (S13 «heading») the "
           "«Продажа» part is already in and build() adds the flat grid: cards twice. Without a fault the result is "
           "the same as the release."),
    Mutant("M21", "a changed byte before `var frag;`", "rieltor/rieltor.js", "/* rieltor.js - draws the tiles",
           "/* rieltor.js - drawz the tiles", "S14", {"S14"},
           "One byte of the first comment: S14 only, the behaviour is the same."),
]


# ================================================================================================ main
def file_sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def set_hash(files: dict[str, bytes]) -> str:
    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(rel.encode() + b"\0" + hashlib.sha256(files[rel]).hexdigest().encode() + b"\n")
    return h.hexdigest()


def header(mode: str, src: dict[str, bytes]):
    head = git("rev-parse", "HEAD").decode().strip()
    tree = git("rev-parse", "HEAD^{tree}").decode().strip()
    dirty = [ln[3:] for ln in git("status", "--porcelain").decode("utf-8").splitlines() if ln.strip()]
    say(f"RIELTOR-SECTIONS mode={mode} head={head} tree={tree} worktree_set_sha256={set_hash(src)} "
        f"dirty={','.join(dirty) or '-'} test_sha256={file_sha(Path(__file__))} base={BASE_SHA} red_base={RED_BASE_SHA}")


def report(run: Run, scope: str) -> tuple[list[str], list[str]]:
    failed, passed = [], []
    for c in CHECKS:
        if c not in run.ran:
            continue
        if run.fails[c]:
            failed.append(c)
            say(f"  FAIL {c}: {run.fails[c][0][:300]}")
            k = len(run.fails[c]) if scope == "debug" else 4      # a debug run prints every reason
            for m in run.fails[c][1:k]:
                say(f"         {m[:300]}")
            if len(run.fails[c]) > k:
                say(f"         ... {len(run.fails[c]) - k} more")
        else:
            passed.append(c)
            say(f"  ok   {c}")
    for n in run.notes:
        if not n.startswith("control"):
            say(f"  note {n}")
    return failed, passed


def check_window(what: str) -> None:
    """The day window is checked before every browser set, not only at the start."""
    why = guard()
    if why:
        raise EnvError(f"before {what}: {why}")


def tree_mismatch(src: dict[str, bytes]) -> list[str]:
    """Served files of the working tree that differ from HEAD^{tree} (added, missing or changed)."""
    head = {}
    for line in git("ls-tree", "-r", "-z", "HEAD").decode("utf-8").split("\0"):
        if not line:
            continue
        meta, rel = line.split("\t", 1)
        _mode, typ, sha = meta.split()
        if typ == "blob" and not SERVE_EXCLUDE.search(rel):
            head[rel] = sha
    bad = sorted(set(head) ^ set(src))
    bad += sorted(rel for rel in set(head) & set(src) if blob_sha(src[rel]) != head[rel])
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--static", action="store_true")
    ap.add_argument("--base", action="store_true")
    ap.add_argument("--mutants", action="store_true")
    ap.add_argument("--mutant", default=None)
    ap.add_argument("--mutants-webkit", action="store_true")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--debug", action="store_true",
                    help="NOT ACCEPTANCE: allows a dirty working tree, --only and --chromium-only; never exits 0")
    ap.add_argument("--only", default=None, help="debug only (needs --debug)")
    ap.add_argument("--chromium-only", action="store_true", help="debug only (needs --debug)")
    a = ap.parse_args(argv)

    release_src = load_release()
    if a.static:
        header("static", release_src)
        bad = s14(release_src)
        say(f"  {'FAIL' if bad else 'ok  '} S14" + (": " + "; ".join(bad) if bad else ""))
        say(f"RIELTOR-SECTIONS status={'fail' if bad else 'ok'} scope=static checks=1 failed={'S14' if bad else '-'}")
        return 1 if bad else 0

    if (a.only or a.chromium_only or a.mutant) and not a.debug:
        say("RIELTOR-SECTIONS status=env reason='--only, --chromium-only and --mutant are debug options: add --debug'")
        return 2
    why = guard()
    if why:
        say(f"RIELTOR-SECTIONS status=env reason={why!r} (only --static runs now)")
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        say(f"RIELTOR-SECTIONS status=env reason='playwright: {e}'")
        return 2

    only = set(x.strip().upper() for x in a.only.split(",")) if a.only else None
    mode = "base" if a.base else ("mutants" if (a.mutants or a.mutant) else "release")
    header(mode, release_src)
    scope = "debug" if a.debug else "full"
    if a.debug:
        say("DEBUG RUN: not an acceptance run (dirty tree and partial checks allowed; a pass exits 3, never 0)")
    trap, canary, site = Trap("trap"), Trap("canary"), SiteServer()
    say(f"SERVERS site={site.origin} trap={trap.origin} canary={canary.origin} proxy={DEAD_PROXY}")
    try:
        diff = tree_mismatch(release_src)
        if diff and not a.debug:
            raise EnvError(f"the served working set differs from HEAD^{{tree}}: {diff[:5]} (commit first or use --debug)")
        if diff:
            say(f"DEBUG dirty served files: {diff[:8]}")
        sv = Served(trap.origin)
        base_src = load_base()
        base = Target("base", base_src, sv.set(base_src), sv)
        base.variants = {}
        old_src = load_red_base()
        old = Target("red-base", old_src, sv.set(old_src), sv)
        old.variants = {}
        if a.base:
            # the red run: the page before the sections is served as the release and is its own reference of S14
            rel = Target("red-base-as-release", old_src, old.served, sv)
        else:
            rel = Target("release", release_src, sv.set(release_src), sv)
        build_variants(rel, old)
        targets: list[tuple[Mutant | None, Target]] = []
        if mode == "mutants":
            chosen = [m for m in MUTANTS if a.mutant is None or m.mid.upper() == a.mutant.upper()]
            if not chosen:
                raise EnvError(f"no mutant {a.mutant}")
            for m in chosen:
                txt = release_src[m.rel].decode("utf-8")
                n = txt.count(m.find)
                if n != 1:
                    raise EnvError(f"{m.mid}: the replacement is found {n} times in {m.rel}")
                msrc = dict(release_src)
                msrc[m.rel] = txt.replace(m.find, m.repl).encode("utf-8")
                ms = dict(rel.served)
                ms[m.rel] = sv.body(m.rel, msrc[m.rel])
                mt = Target(m.mid, msrc, ms, sv)
                build_variants(mt, old)
                targets.append((m, mt))
        say(f"PREPARED sets: base={len(base.served)} files, red_base={len(old.served)} files, release={len(rel.served)} files, "
            f"variants={len(rel.variants)}, mutants={len(targets)}; no working API address left")

        def finish(code_ok: int, failed: list[str]) -> int:
            """A debug run never gives the acceptance code 0."""
            if a.debug:
                return 1 if failed else 3
            return code_ok

        with sync_playwright() as p:
            if mode in ("release", "base"):
                run = Run(p, site, trap, canary, rel, base, webkit=not a.chromium_only, only=only, repeat=a.repeat)
                run.browsers()
                if run.wants("S14"):
                    run.ran.add("S14")
                    for m in s14(rel.src, red_base_file if a.base else base_file):
                        run.fail("S14", m)
                say(f"RESULT {mode}:")
                failed, passed = report(run, scope)
                if not a.debug and run.ran != set(CHECKS):
                    raise EnvError(f"a full run did not execute every check: missing {sorted(set(CHECKS) - run.ran)}")
                tail = (f"scope={scope} repeat={a.repeat} checks={len(run.ran)} pass={len(passed)} fail={len(failed)} "
                        f"failed={','.join(failed) or '-'}")
                if mode == "base":
                    need = {"S1", "S2", "S3", "S4", "S5"}
                    as_expected = need <= set(failed) and "S14" in passed
                    say(f"BASE-RED expected=code 1, red S1-S5, green S14: {'yes' if as_expected else 'NO'}")
                    say(f"RIELTOR-SECTIONS status={'fail' if failed else 'ok'} mode=base {tail}")
                    if a.debug:
                        return 3 if as_expected else 1
                    return 1 if as_expected else 2
                status = ("fail" if failed else "ok") if not a.debug else ("debug-fail" if failed else "debug-pass")
                say(f"RIELTOR-SECTIONS status={status} mode=release {tail}")
                return finish(1 if failed else 0, failed)

            # mutants: the release first (Chromium), it must be fully green
            base_s8: dict = {}
            check_window("the reference run of the mutants")
            run0 = Run(p, site, trap, canary, rel, base, webkit=a.mutants_webkit, base_s8=base_s8, repeat=a.repeat)
            run0.browsers()
            run0.ran.add("S14")
            for m in s14(rel.src):
                run0.fail("S14", m)
            say("RESULT release (the reference of the mutant runs):")
            f0, _ = report(run0, "mutant-ref")
            ref_msgs: dict[str, set[str]] = {}
            if f0 or run0.stray or run0.ran != set(CHECKS):
                if not a.debug or run0.stray or run0.ran != set(CHECKS):
                    say(f"RIELTOR-SECTIONS-MUTANTS status=env reason='the release is not green: {f0} stray={run0.stray[:2]}'")
                    return 2
                # debug only: a red reference. A mutant check counts as red only with a reason the reference does
                # not have; never an acceptance result
                ref_msgs = {c: set(run0.fails[c]) for c in f0}
                say(f"DEBUG the reference is red in {f0}: a mutant is red there only with a new reason (not acceptance)")
            mismatch = 0
            for m, mt in targets:
                check_window(f"mutant {m.mid}")
                run = Run(p, site, trap, canary, mt, base, webkit=a.mutants_webkit, base_s8=base_s8, label=m.mid,
                          repeat=a.repeat)
                run.allow_s12_errors = m.errors_ok
                run.browsers()
                run.ran.add("S14")
                for msg in s14(mt.src):
                    run.fail("S14", msg)
                red = {c for c in CHECKS if set(run.fails[c]) - ref_msgs.get(c, set())}
                ok = red == m.red and m.target in red and not run.stray and run.ran == set(CHECKS)
                mismatch += not ok
                say(f"MUTANT {m.mid} «{m.title}» target={m.target} red={sorted(red, key=lambda c: int(c[1:]))} "
                    f"expected={sorted(m.red, key=lambda c: int(c[1:]))} stray_errors={len(run.stray)} -> {'match' if ok else 'MISMATCH'}")
                if not ok:
                    for c in sorted(red ^ m.red, key=lambda c: int(c[1:])):
                        say(f"    {c}: {(run.fails[c] or ['green, expected red'])[0][:240]}")
                    for s in run.stray[:3]:
                        say(f"    stray: {s[:200]}")
            say(f"RIELTOR-SECTIONS-MUTANTS status={'ok' if not mismatch else 'env'} scope={scope} repeat={a.repeat} "
                f"mutants={len(targets)} matched={len(targets) - mismatch} "
                f"browsers={'chromium+webkit' if a.mutants_webkit else 'chromium'}")
            if mismatch:
                return 2
            return 3 if a.debug else 0
    except EnvError as e:
        say(f"RIELTOR-SECTIONS status=env reason={str(e)!r}")
        return 2
    finally:
        for s in (site, trap, canary):
            try:
                s.close()
            except Exception:
                pass


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
