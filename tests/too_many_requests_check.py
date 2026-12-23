#!/usr/bin/env python
"""Gate of the 429 answer («Слишком много запросов подряд»): every API caller of the site shows the clear text, the button
is active again, the typed data stays, and nothing that costs money is sent twice by itself.
The site is served from the tree; api.ai-vibes.ru is replaced by scripted answers (no real API, no bank).
  python tests/too_many_requests_check.py            # all cases; a part of a case name runs only it (в pdf)
  а) окно оплаты (/, assets/pay.js): 429 без заголовка и с Retry-After — текст, кнопка активна, почта и контакт на месте,
     один запрос; второе нажатие — запрос уходит снова с тем же ключом; ответа нет (429 без CORS-заголовков — с настоящего
     локального HTTP-сервера; нет сети) — свой текст с «нажмите ещё раз» и «напишите нам»;
  б) «Ведомость из РД»: 429 на заказ — текст, файл и почта на месте; 429 или нет ответа на загрузке файла — второе нажатие
     досылает файл в тот же заказ, второго заказа нет; 429 в опросе статуса — пауза и продолжение; 429 не кончился —
     «Заказ принят. … нажмите ещё раз», и второе нажатие спрашивает статус того же заказа;
  в) «Таблицы из PDF»: 429 на заказ — текст и кнопка «Попробовать ещё раз»; 429 на загрузке — кнопка досылает файл в тот же
     заказ; 429 на /api/orders/pay — кнопка оплаты снова активна, к банку не уходим; 429 в опросе статуса — пауза;
  г) «Комплект ИД»: 429 на втором файле — первый не помечен плохим и повторно не отправляется;
  д) /rieltor/: 429 в форме оплаты услуги — текст, кнопка активна, один запрос; ответа нет — свой текст;
  е) /rate.html: 429 на оценку — текст, кнопка активна; 429 на открытие формы — «обновите страницу»;
  ж) /spasibo/: 429 в опросе ссылки на бота — пауза и продолжение; Retry-After больше двух минут — «обновите страницу»;
     ответа нет — пауза и продолжение.
Last line: TMR-PY status=ok|fail checks=n/n
"""
from __future__ import annotations

import http.server
import json
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.sync_api import sync_playwright  # noqa: E402

from v2_gate import Served, block_metrika  # noqa: E402
from idk_page_check import serve_open_page  # noqa: E402
from v2_pay_check import CONTACT, EMAIL, Site, flow_ok  # noqa: E402

API = "https://api.ai-vibes.ru"
PAY_HOST = "pay.tbank-online.com"
PDF = Path(__file__).resolve().parent / "fixtures" / "text.pdf"
NGINX_PAGE = ("<html><head><title>429 Too Many Requests</title></head>"
              "<body><center><h1>429 Too Many Requests</h1></center></body></html>")
T0 = "Слишком много запросов подряд. "
AGAIN = T0 + "Подождите минуту и нажмите ещё раз."
POLL_1 = T0 + "Подождите 1 секунду — статус заказа обновится сам."
NO_ANSWER = "Сервер не ответил. Проверьте интернет, подождите минуту и нажмите ещё раз."
NO_ANSWER_PAY = NO_ANSWER + " Не получится — напишите нам, оформим заказ вручную."
NO_ANSWER_POLL = "Сервер не ответил. Подождите минуту — статус заказа обновится сам."
NO_NETWORK = (0, {}, None)                            # the request gets no answer at all
BANK = re.compile(rf"^https://{re.escape(PAY_HOST)}/")
RESULTS: list[tuple[bool, str]] = []


def check(ok: bool, name: str, detail: str = "") -> bool:
    RESULTS.append((bool(ok), name))
    if not ok:
        print(f"  FAIL {name}" + (f" ({detail[:200]})" if detail else ""), flush=True)
    return bool(ok)


class Api:
    """Scripted stand-in for api.ai-vibes.ru. `plan` maps "METHOD path" to the list of its answers, the last one repeats.
    An answer is (status, headers, body): the body is a dict (JSON) or a string (sent as is); status 0 — the request
    gets no answer at all (no network). `calls` and `keys` are the log."""

    def __init__(self, **plan):
        self.plan = plan
        self.calls: list[tuple[str, float]] = []      # (method + path, moment)
        self.keys: list[tuple[str, str]] = []         # (method + path, Idempotency-Key)
        self.parked: list = []

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def handle(self, route, request):
        origin = request.headers.get("origin", "*")
        cors = {"access-control-allow-origin": origin, "vary": "Origin",
                "access-control-allow-headers": "content-type, authorization, idempotency-key",
                "access-control-allow-methods": "POST, GET, OPTIONS"}
        path = urlparse(request.url).path
        if request.method == "OPTIONS":
            return route.fulfill(status=204, headers=cors)
        if request.method == "GET" and path == "/api/products/status":
            # the catalog asks which tiles are open when the page loads; not a request of the order flow
            return route.fulfill(status=200, headers=cors, content_type="application/json", body='{"pdf_tables":"public"}')
        name = f"{request.method} {path}"
        self.calls.append((name, time.time()))
        if "idempotency-key" in request.headers:
            self.keys.append((name, request.headers["idempotency-key"]))
        answers = self.plan.get(name) or [(200, {}, {"ok": True})]
        status, headers, body = answers[min(self.count(name) - 1, len(answers) - 1)]
        if status == 0:
            return route.abort()      # the request gets no answer at all (no network)
        if "Retry-After" in headers:
            # the page reads the header only when the server exposes it
            cors["access-control-expose-headers"] = "Retry-After"
        if isinstance(body, str):
            return route.fulfill(status=status, headers={**cors, **headers}, content_type="text/html", body=body)
        return route.fulfill(status=status, headers={**cors, **headers}, content_type="application/json", body=json.dumps(body))


class NoCorsApi:
    """A real HTTP stand-in for the API host. Without CORS (`cors = False`) every answer is the 429 page of nginx limit_req
    the way nginx makes it before the app adds its headers — also to the preflight OPTIONS; the browser hides such an
    answer from the page. (An answer mocked by the browser driver stays readable, so this one goes over a real socket.)
    With CORS (`cors = True`) the API works again: the preflight passes, an order is made with its payment link.
    Keeps the same log as Api: calls, keys, count()."""

    def __init__(self):
        self.cors = False
        self.calls: list[tuple[str, float]] = []
        api = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def _answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                api.calls.append((f"{self.command} {self.path.split('?')[0]}", time.time()))
                if api.cors:
                    allow = {"Access-Control-Allow-Origin": self.headers.get("Origin") or "*",
                             "Access-Control-Allow-Methods": "POST, OPTIONS",
                             "Access-Control-Allow-Headers": "content-type, idempotency-key"}
                    if self.command == "OPTIONS":
                        self.send_response(204)
                        for name, value in allow.items():
                            self.send_header(name, value)
                        self.end_headers()
                        return
                    body = json.dumps(PAY_OK[2]).encode()
                    self.send_response(200)
                    headers = {**allow, "Content-Type": "application/json"}
                else:
                    body = NGINX_PAGE.encode()
                    self.send_response(429)
                    headers = {"Content-Type": "text/html"}
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_OPTIONS = _answer

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def count(self, name: str) -> int:
        return sum(1 for n, _ in self.calls if n == name)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def open_ctx(br, base, api: Api):
    """A browser page of the served site: the API is the stand-in, the bank pages are a stub, nothing leaves the machine."""
    ctx = br.new_context(viewport={"width": 1440, "height": 900}, locale="ru-RU")
    host = urlparse(base).netloc
    ctx.route(re.compile(rf"^https?://(?!(?:{re.escape(host)}|127\.0\.0\.1|localhost)(?::|/|$))"), lambda r: r.abort())
    ctx.route(re.compile(r"^https://(securepay\.tinkoff\.ru|pay\.tbank-online\.com)/"),
              lambda r: r.fulfill(status=200, content_type="text/html", body="<!doctype html><title>pay-stub</title>stub"))
    ctx.route(re.compile(r"^https://api\.ai-vibes\.ru/"), api.handle)
    block_metrika(ctx)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)[:120]))
    return ctx, page, errors


def flat(page, selector: str) -> str:
    return re.sub(r"\s+", " ", page.locator(selector).inner_text()).strip()


def wait_text(page, selector: str, text: str, timeout: int = 10000) -> bool:
    """True when the element shows exactly `text` (a note that lives a second counts too)."""
    try:
        page.wait_for_function("([s, t]) => (document.querySelector(s)?.textContent || '').trim() === t",
                               arg=[selector, text], timeout=timeout)
        return True
    except Exception:
        return False


def wait_calls(page, api: Api, name: str, n: int, timeout: float = 10.0) -> bool:
    """True when the API stand-in has seen `n` requests of that kind. The waiting is done by the page: the answers of the
    stand-in are given only while the main thread is inside a call of the browser."""
    end = time.time() + timeout
    while time.time() < end:
        if api.count(name) >= n:
            return True
        page.wait_for_timeout(100)
    return False


def no_errors(errors, where: str) -> bool:
    return check(not errors, f"{where}: no page errors", "; ".join(errors))


def short_pauses(ctx) -> None:
    """A pause without Retry-After lasts a minute on the site; here one second. The module keeps the number in a plain
    field, so the page is told the shorter one the moment the module is published (also on a page whose poll starts at load)."""
    ctx.add_init_script("""(() => { let value; Object.defineProperty(window, 'AIVibesTooManyRequests', {
      configurable: true, get() { return value; }, set(v) { v.DEFAULT_SECONDS = 1; value = v; } }); })();""")


# ---------------------------------------------------------------- а) the pay window (assets/pay.js)
def case_pay_window(br, base):
    for label, headers, want in (("no header", {}, AGAIN),
                                 ("Retry-After 7", {"Retry-After": "7"}, T0 + "Подождите 7 секунд и нажмите ещё раз.")):
        api = Api(**{"POST /api/orders": [(429, headers, NGINX_PAGE)]})
        s = Site(br, base, api)
        try:
            s.goto("/")
            idx = next(i for i, b in enumerate(s.buttons()) if b["id"] == "setup-start")
            k, _ = flow_ok(s, idx)
            check(k == "error", f"pay {label}: the error state", str(k))
            st = s.pg.inner_text("#pay-status").strip()
            check(st == want, f"pay {label}: the text in #pay-status", st)
            check(not s.pg.is_disabled("#pay-submit"), f"pay {label}: the pay button is active again")
            check(s.pg.input_value("#pay-email") == EMAIL and s.pg.input_value("#pay-contact") == CONTACT,
                  f"pay {label}: the typed e-mail and contact stay")
            s.pg.wait_for_timeout(1200)
            n = api.count("POST /api/orders")
            check(n == 1, f"pay {label}: one request, nothing is repeated by itself", str(n))
            # the second press is the user's own: the request goes again, with the same key
            api.plan["POST /api/orders"] = [PAY_OK]
            s.submit()
            s.pg.wait_for_url(BANK, timeout=10000)
            same = len(api.keys) == 2 and api.keys[0][1] == api.keys[1][1]
            check(api.count("POST /api/orders") == 2 and same, "pay: the second press sends the request again with the same key")
            no_errors(s.errors, f"pay {label}")
        finally:
            s.close()


# a made order with its payment link (the amount is the one the page shows for setup-start)
PAY_OK = (200, {}, {"order_id": "a" * 32, "order_number": "AV-0123ABCD", "payment_required": True,
                    "payment_url": f"https://{PAY_HOST}/new/abc", "amount": 2500000})


def case_pay_no_answer(br, base):
    """No answer at all. 1) The 429 page of nginx limit_req comes from a real HTTP server without CORS headers — the way
    nginx makes it before the app adds them: the browser hides it from the page. 2) No network. In both the text asks
    to wait and press again and keeps «write to us» as the way around; the next press goes with the same key."""
    label = "429 without CORS headers"
    real = NoCorsApi()
    s = Site(br, base, None, api=real.url, bypass_csp=True)   # the API of the page is the real server
    try:
        s.goto("/")
        idx = next(i for i, b in enumerate(s.buttons()) if b["id"] == "setup-start")
        k, _ = flow_ok(s, idx)
        check(k == "error", f"pay {label}: the error state", str(k))
        st = s.pg.inner_text("#pay-status").strip()
        check(st == NO_ANSWER_PAY, f"pay {label}: the text in #pay-status", st)
        check(not s.pg.is_disabled("#pay-submit"), f"pay {label}: the pay button is active again")
        check(s.pg.input_value("#pay-email") == EMAIL and s.pg.input_value("#pay-contact") == CONTACT,
              f"pay {label}: the typed e-mail and contact stay")
        s.pg.wait_for_timeout(1200)
        # the answer is hidden by the browser; nothing is repeated by itself. (The browser driver answers the preflight
        # by itself; without the driver the preflight gets the same 429 and the order request is not even sent.)
        seen = [name for name, _ in real.calls]
        check(seen == ["POST /api/orders"], f"pay {label}: one request, nothing is repeated by itself", str(seen))
        real.cors = True   # the server answers again
        s.submit()
        s.pg.wait_for_url(BANK, timeout=10000)
        seen = [name for name, _ in real.calls]
        check(seen == ["POST /api/orders"] * 2, f"pay {label}: the second press makes the order and opens the bank", str(seen))
        no_errors(s.errors, f"pay {label}")
    finally:
        s.close()
        real.close()
    label = "no network"
    api = Api(**{"POST /api/orders": [NO_NETWORK]})
    s = Site(br, base, api)
    try:
        s.goto("/")
        idx = next(i for i, b in enumerate(s.buttons()) if b["id"] == "setup-start")
        k, _ = flow_ok(s, idx)
        check(k == "error", f"pay {label}: the error state", str(k))
        st = s.pg.inner_text("#pay-status").strip()
        check(st == NO_ANSWER_PAY, f"pay {label}: the text in #pay-status", st)
        check(not s.pg.is_disabled("#pay-submit"), f"pay {label}: the pay button is active again")
        check(s.pg.input_value("#pay-email") == EMAIL and s.pg.input_value("#pay-contact") == CONTACT,
              f"pay {label}: the typed e-mail and contact stay")
        s.pg.wait_for_timeout(1200)
        check(api.count("POST /api/orders") == 1, f"pay {label}: one request, nothing is repeated by itself", str(api.calls))
        api.plan["POST /api/orders"] = [PAY_OK]
        s.submit()
        s.pg.wait_for_url(BANK, timeout=10000)
        same = len(api.keys) == 2 and api.keys[0][1] == api.keys[1][1]
        check(api.count("POST /api/orders") == 2 and same, f"pay {label}: the second press sends the request again with the same key")
        no_errors(s.errors, f"pay {label}")
    finally:
        s.close()


# ---------------------------------------------------------------- б) «Ведомость материалов из РД»
VD = "#vd-dialog"
VD_ORDER = {"order_id": "vd" + "0" * 24, "order_token": "order_VD", "upload_token": "upload_VD", "payment_required": True}
VD_QUEUED = {"stage": "queued", "message": "Файл принят. Проверяем статус заказа."}
VD_PARSING = {"stage": "parsing", "message": "Извлекаем объёмы из чертежа"}


def open_vedomost(page, base):
    page.goto(base + "/products.html")
    page.wait_for_selector('[data-product="material-takeoff"] a[data-vd-open]', timeout=15000)
    page.click('[data-product="material-takeoff"] a[data-vd-open]')
    page.wait_for_function("() => document.querySelector('#vd-dialog').open", timeout=5000)


def fill_vedomost(page):
    page.set_input_files(f"{VD} #file", str(PDF))
    page.fill(f"{VD} #email", EMAIL)
    page.check(f"{VD} #consent")


def case_vedomost(br, base):
    # 429 on the order itself
    api = Api(**{"POST /api/orders": [(429, {"Retry-After": "2"}, NGINX_PAGE)], "GET /api/status": [(200, {}, VD_QUEUED)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        open_vedomost(page, base)
        fill_vedomost(page)
        page.click(f"{VD} #submitBtn")
        want = T0 + "Подождите 2 секунды и нажмите ещё раз."
        check(wait_text(page, f"{VD} #message", want), "vedomost: 429 on the order -> the text", flat(page, f"{VD} #message"))
        check("bad" in (page.get_attribute(f"{VD} #message", "class") or ""), "vedomost: the usual error style of the site")
        check(page.is_enabled(f"{VD} #submitBtn"), "vedomost: the send button is active again")
        kept = page.input_value(f"{VD} #email") == EMAIL and page.evaluate("() => document.querySelector('#vd-dialog #file').files.length") == 1
        check(kept, "vedomost: the file and the e-mail stay")
        page.wait_for_timeout(1200)
        check(api.count("POST /api/orders") == 1, "vedomost: one request, nothing is repeated by itself")
        api.plan["POST /api/orders"] = [(200, {}, VD_ORDER)]
        page.click(f"{VD} #submitBtn")
        reached = wait_calls(page, api, "GET /api/status", 1)
        seen = f"orders={api.count('POST /api/orders')} uploads={api.count('POST /api/upload')} status={api.count('GET /api/status')} msg={flat(page, f'{VD} #message')!r}"
        check(reached, "vedomost: the second press makes the order and reaches the status", seen)
        check(api.count("POST /api/orders") == 2 and api.count("POST /api/upload") == 1, "vedomost: the second press sends one order", seen)
        no_errors(errors, "vedomost order")
    finally:
        ctx.close()
    # 429 in the status poll: a pause, then the poll goes on; a second order is never made
    api = Api(**{"POST /api/orders": [(200, {}, VD_ORDER)],
                 "GET /api/status": [(429, {"Retry-After": "1"}, NGINX_PAGE), (200, {}, VD_PARSING)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        open_vedomost(page, base)
        fill_vedomost(page)
        page.click(f"{VD} #submitBtn")
        check(wait_text(page, f"{VD} #message", POLL_1), "vedomost: 429 in the poll -> the note", flat(page, f"{VD} #message"))
        check(page.is_disabled(f"{VD} #submitBtn"), "vedomost: the order is still in progress during the pause")
        check(wait_text(page, f"{VD} #message", VD_PARSING["message"]), "vedomost: the usual text is back at the next answer",
              flat(page, f"{VD} #message"))
        check(page.is_disabled(f"{VD} #submitBtn"), "vedomost: the poll goes on by itself")
        t = [when for name, when in api.calls if name == "GET /api/status"]
        gap = t[1] - t[0] if len(t) >= 2 else -1
        check(0.9 <= gap <= 4.5, "vedomost: the poll waited the Retry-After second and no more", f"{gap:.2f} s")
        check(api.count("POST /api/orders") == 1 and api.count("POST /api/upload") == 1, "vedomost: no new order during the pause")
        no_errors(errors, "vedomost poll")
    finally:
        ctx.close()
    # the file does not reach the made order (the 429, then no answer): the next press uploads it to the SAME order
    for label, answer, want in (("429", (429, {"Retry-After": "2"}, NGINX_PAGE), T0 + "Подождите 2 секунды и нажмите ещё раз."),
                                ("no answer", NO_NETWORK, NO_ANSWER)):
        api = Api(**{"POST /api/orders": [(200, {}, VD_ORDER)], "POST /api/upload": [answer], "GET /api/status": [(200, {}, VD_QUEUED)]})
        ctx, page, errors = open_ctx(br, base, api)
        try:
            open_vedomost(page, base)
            fill_vedomost(page)
            page.click(f"{VD} #submitBtn")
            check(wait_text(page, f"{VD} #message", want), f"vedomost {label} on the upload -> the text", flat(page, f"{VD} #message"))
            check(page.is_enabled(f"{VD} #submitBtn"), f"vedomost {label} on the upload: the send button is active again")
            page.wait_for_timeout(1200)
            check(api.count("POST /api/upload") == 1, f"vedomost {label} on the upload: nothing is repeated by itself")
            api.plan["POST /api/upload"] = [(200, {}, {"ok": True})]
            page.click(f"{VD} #submitBtn")
            reached = wait_calls(page, api, "GET /api/status", 1)
            seen = f"orders={api.count('POST /api/orders')} uploads={api.count('POST /api/upload')} status={api.count('GET /api/status')}"
            check(reached and api.count("POST /api/orders") == 1 and api.count("POST /api/upload") == 2,
                  f"vedomost {label} on the upload: the second press uploads the file to the same order, no second order", seen)
            no_errors(errors, f"vedomost upload {label}")
        finally:
            ctx.close()
    # the 429 outlasts the status poll (five pauses): the order is accepted, the next press asks its status again
    api = Api(**{"POST /api/orders": [(200, {}, VD_ORDER)],
                 "GET /api/status": [(429, {"Retry-After": "1"}, NGINX_PAGE)] * 6 + [(200, {}, VD_PARSING)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        open_vedomost(page, base)
        fill_vedomost(page)
        page.click(f"{VD} #submitBtn")
        # the last 429 of the row carries its own Retry-After: the text names that wait
        check(wait_text(page, f"{VD} #message", "Заказ принят. " + T0 + "Подождите 1 секунду и нажмите ещё раз.", timeout=20000),
              "vedomost: the 429 outlasts the poll -> the text says the order is accepted", flat(page, f"{VD} #message"))
        check(page.is_enabled(f"{VD} #submitBtn"), "vedomost: the send button is active again after the poll stops")
        page.wait_for_timeout(1500)
        check(api.count("GET /api/status") == 6 and api.count("POST /api/orders") == 1,
              "vedomost: five pauses, then the poll stops; one order", str(api.count("GET /api/status")))
        page.click(f"{VD} #submitBtn")
        check(wait_text(page, f"{VD} #message", VD_PARSING["message"], timeout=10000),
              "vedomost: the second press asks the status of the same order", flat(page, f"{VD} #message"))
        seen = f"orders={api.count('POST /api/orders')} uploads={api.count('POST /api/upload')} status={api.count('GET /api/status')}"
        check(api.count("POST /api/orders") == 1 and api.count("POST /api/upload") == 1 and api.count("GET /api/status") >= 7,
              "vedomost: the second press makes no second order and sends no file again", seen)
        no_errors(errors, "vedomost stalled poll")
    finally:
        ctx.close()


# ---------------------------------------------------------------- в) «Таблицы из PDF»
PT = "#pt-dialog"
PT_ORDER = {"order_id": "pt" + "0" * 24, "order_token": "order_TEST", "upload_token": "upload_TEST",
            "payment_required": True, "payment_stage": "after_check"}
PT_PENDING = {"stage": "awaiting_payment", "message": "", "payment_url": None, "precheck": "pending", "precheck_message": "Проверяем файл…"}
PT_OK = {"stage": "awaiting_payment", "message": "", "payment_url": None, "precheck": "ok",
         "precheck_message": "Файл подходит. Можно оплатить.", "can_pay": True}
PT_MSG = f"{PT} [data-pt=message]"
PT_PAY = f"{PT} .pt-pay"


def open_pt(page, base):
    page.goto(base + "/products.html")
    page.wait_for_selector('[data-product="pdf-tables"] a[data-pt-open]', timeout=15000)
    page.click('[data-product="pdf-tables"] a[data-pt-open]')
    page.wait_for_function("() => document.querySelector('#pt-dialog').open", timeout=5000)


def fill_pt(page):
    # the check starts by itself once the file, the e-mail and the consent are in place
    page.set_input_files(f"{PT} [data-pt=file]", str(PDF))
    page.fill(f"{PT} [data-pt=email]", EMAIL)
    page.check(f"{PT} [data-pt=consent]")


def case_pdf_tables(br, base):
    # 429 on the order: there is no «send» button here, so the dialog offers one
    api = Api(**{"POST /api/orders": [(429, {}, NGINX_PAGE)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        open_pt(page, base)
        fill_pt(page)
        check(wait_text(page, PT_MSG, AGAIN), "pdf: 429 on the order -> the text", flat(page, PT_MSG))
        check(page.get_attribute(PT_MSG, "data-state") == "bad", "pdf: the usual error style of the dialog")
        check(page.is_enabled(f"{PT} [data-pt=email]") and page.is_enabled(f"{PT} [data-pt=file]"), "pdf: the form is open again")
        kept = page.input_value(f"{PT} [data-pt=email]") == EMAIL and page.evaluate("() => document.querySelector('#pt-dialog [data-pt=file]').files.length") == 1
        check(kept, "pdf: the file and the e-mail stay")
        check(flat(page, f"{PT} .pt-retry") == "Попробовать ещё раз", "pdf: the «Попробовать ещё раз» button", flat(page, f"{PT} .pt-retry"))
        page.wait_for_timeout(1200)
        check(api.count("POST /api/orders") == 1, "pdf: one request, nothing is repeated by itself")
        api.plan["POST /api/orders"] = [(200, {}, PT_ORDER)]
        page.click(f"{PT} .pt-retry")
        page.wait_for_selector(f"{PT} .pt-ladder", timeout=10000)
        check(api.count("POST /api/orders") == 2 and api.count("POST /api/upload") == 1, "pdf: the retry button makes the order")
        check(flat(page, PT_MSG) != AGAIN, "pdf: the text of the 429 is gone after the retry")
        no_errors(errors, "pdf order")
    finally:
        ctx.close()
    # 429 on the payment link
    api = Api(**{"POST /api/orders": [(200, {}, PT_ORDER)], "GET /api/status": [(200, {}, PT_OK)],
                "POST /api/orders/pay": [(429, {}, NGINX_PAGE)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        open_pt(page, base)
        fill_pt(page)
        page.wait_for_selector(PT_PAY, timeout=15000)
        page.click(PT_PAY)
        check(wait_text(page, PT_MSG, AGAIN), "pdf: 429 on /api/orders/pay -> the text", flat(page, PT_MSG))
        check(page.is_enabled(PT_PAY), "pdf: the pay button is active again")
        check(page.get_attribute(PT, "data-locked") is None, "pdf: the dialog is not left locked")
        page.wait_for_timeout(1200)
        check(api.count("POST /api/orders/pay") == 1 and page.url.startswith(base), "pdf: the payment request is not repeated by itself, no trip to the bank")
        api.plan["POST /api/orders/pay"] = [(200, {}, {"payment_url": f"https://{PAY_HOST}/new/abc"})]
        page.click(PT_PAY)
        page.wait_for_url(BANK, timeout=10000)
        check(api.count("POST /api/orders/pay") == 2, "pdf: the second press opens the bank")
        no_errors(errors, "pdf pay")
    finally:
        ctx.close()
    # 429 in the status poll
    api = Api(**{"POST /api/orders": [(200, {}, PT_ORDER)],
                 "GET /api/status": [(429, {"Retry-After": "1"}, NGINX_PAGE), (200, {}, PT_OK)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        open_pt(page, base)
        fill_pt(page)
        check(wait_text(page, PT_MSG, POLL_1), "pdf: 429 in the poll -> the note", flat(page, PT_MSG))
        page.wait_for_selector(PT_PAY, timeout=10000)
        check(flat(page, PT_MSG) == "Файл подошёл. Оплатите — и заказ сразу уйдёт в работу.", "pdf: the usual text is back at the next answer", flat(page, PT_MSG))
        check(api.count("POST /api/orders") == 1 and api.count("GET /api/status") == 2, "pdf: one order, the poll went on after the pause")
        no_errors(errors, "pdf poll")
    finally:
        ctx.close()
    # 429 on the upload: the order is made, the retry button brings the file to it — no second order
    api = Api(**{"POST /api/orders": [(200, {}, PT_ORDER)], "POST /api/upload": [(429, {}, NGINX_PAGE)], "GET /api/status": [(200, {}, PT_OK)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        open_pt(page, base)
        fill_pt(page)
        check(wait_text(page, PT_MSG, AGAIN), "pdf: 429 on the upload -> the text", flat(page, PT_MSG))
        check(flat(page, f"{PT} .pt-retry") == "Попробовать ещё раз", "pdf: 429 on the upload -> the «Попробовать ещё раз» button",
              flat(page, f"{PT} .pt-retry"))
        page.wait_for_timeout(1200)
        check(api.count("POST /api/upload") == 1, "pdf: one upload request, nothing is repeated by itself")
        api.plan["POST /api/upload"] = [(200, {}, {"ok": True})]
        page.click(f"{PT} .pt-retry")
        page.wait_for_selector(PT_PAY, timeout=15000)
        seen = f"orders={api.count('POST /api/orders')} uploads={api.count('POST /api/upload')}"
        check(api.count("POST /api/orders") == 1 and api.count("POST /api/upload") == 2,
              "pdf: the retry uploads the file to the same order, no second order", seen)
        no_errors(errors, "pdf upload")
    finally:
        ctx.close()


# ---------------------------------------------------------------- г) «Комплект исполнительной документации»
IDK_ORDER = {"order_id": "idk" + "0" * 23, "order_number": "AV-0123ABCD", "order_token": "order_IDK", "upload_token": "upload_IDK"}
IDK_QUEUED = {"stage": "queued", "message": "Идёт бесплатный разбор."}


def case_idk(br, base):
    # the second file meets the 429: the first one is stored and must not be sent again
    api = Api(**{"POST /api/orders": [(200, {}, IDK_ORDER)], "POST /api/upload": [(200, {}, {"ok": True}), (429, {}, NGINX_PAGE)],
                "GET /api/status": [(200, {}, IDK_QUEUED)]})
    ctx, page, errors = open_ctx(br, base, api)
    serve_open_page(ctx)      # orders are closed since 2026-12-23: the page with the form comes from git
    try:
        page.goto(base + "/id-komplekt.html")
        page.wait_for_selector('[data-idk="submit"]', timeout=15000)
        page.set_input_files('[data-idk="file"]', [
            {"name": n, "mimeType": "application/pdf", "buffer": PDF.read_bytes()} for n in ("a.pdf", "b.pdf")])
        page.fill('[data-idk="email"]', EMAIL)
        page.locator('[data-idk="consent"]').click()
        page.click('[data-idk="submit"]')
        check(wait_text(page, '[data-idk="message"]', AGAIN), "idk: 429 on the second file -> the text", flat(page, '[data-idk="message"]'))
        check(page.is_enabled('[data-idk="submit"]'), "idk: the send button is active again")
        check(page.locator(".idk-file-mark--bad").count() == 0 and page.locator(".idk-file").count() == 2,
              "idk: the file is not marked as refused")
        page.wait_for_timeout(1200)
        check(api.count("POST /api/upload") == 2, "idk: nothing is repeated by itself")
        api.plan["POST /api/upload"] = [(200, {}, {"ok": True})]
        page.click('[data-idk="submit"]')
        finished = wait_calls(page, api, "POST /api/idk/submit", 1)
        seen = f"orders={api.count('POST /api/orders')} uploads={api.count('POST /api/upload')} submit={api.count('POST /api/idk/submit')}"
        check(finished, "idk: the second press finishes the order", seen)
        check(api.count("POST /api/upload") == 3 and api.count("POST /api/orders") == 1, "idk: the second press sends only the file that was not accepted", seen)
        check(flat(page, '[data-idk="message"]') != AGAIN, "idk: the text of the 429 is gone")
        no_errors(errors, "idk")
    finally:
        ctx.close()


# ---------------------------------------------------------------- д) the pay form of a service on /rieltor/
def case_rieltor(br, base):
    name = "POST /api/uslugi-site/order"
    for label, answer, want in (("nginx page", (429, {}, NGINX_PAGE), AGAIN),
                                ("app JSON", (429, {"Retry-After": "3"}, {"error": "rate_limited"}), T0 + "Подождите 3 секунды и нажмите ещё раз."),
                                ("no answer", NO_NETWORK, NO_ANSWER_PAY)):
        api = Api(**{name: [answer]})
        ctx, page, errors = open_ctx(br, base, api)
        try:
            page.goto(base + "/rieltor/")
            page.wait_for_selector("[data-uslugi-id] button.rl-btn-pay", timeout=15000)
            tile = page.locator("[data-uslugi-id]").filter(has=page.locator("button.rl-btn-pay")).first
            tile.locator("button.rl-btn-pay").click()
            page.wait_for_selector(".rl-pay", timeout=5000)
            tile.locator(".rl-pay-email").fill(EMAIL)
            tile.locator(".rl-pay-check").check()
            tile.locator(".rl-pay button[type=submit]").click()
            check(wait_text(page, ".rl-pay-err", want), f"rieltor {label}: the text", flat(page, ".rl-pay-err"))
            check(page.is_enabled(".rl-pay button[type=submit]"), f"rieltor {label}: the pay button is active again")
            check(page.input_value(".rl-pay-email") == EMAIL, f"rieltor {label}: the typed e-mail stays")
            page.wait_for_timeout(1200)
            check(api.count(name) == 1, f"rieltor {label}: one request, nothing is repeated by itself")
            api.plan[name] = [(200, {}, {"order": "usl-1a2b3c4d", "payment_url": f"https://{PAY_HOST}/pay-stub", "r": "r0123456789abcdef"})]
            page.click(".rl-pay button[type=submit]")
            page.wait_for_url(BANK, timeout=10000)
            same = len(api.keys) == 2 and api.keys[0][1] == api.keys[1][1]
            check(api.count(name) == 2 and same, "rieltor: the second press sends the request again with the same key")
            no_errors(errors, f"rieltor {label}")
        finally:
            ctx.close()


# ---------------------------------------------------------------- е) the rating page
def case_rate(br, base):
    # the 429 on the rating itself, and no answer at all
    for label, answer, want in (("429", (429, {}, NGINX_PAGE), AGAIN), ("no answer", NO_NETWORK, NO_ANSWER)):
        api = Api(**{"GET /api/rate": [(200, {}, {"reasons": ["extraction_wrong", "other"]})], "POST /api/rate": [answer]})
        ctx, page, errors = open_ctx(br, base, api)
        try:
            page.goto(base + "/rate.html#t=token-123")
            page.wait_for_selector(".rate-form", timeout=10000)
            page.locator(".score-button").first.click()
            page.click(".rate-form button[type=submit]")
            check(wait_text(page, ".rate-error", want), f"rate {label} on the rating -> the text", flat(page, ".rate-error"))
            check(page.is_enabled(".rate-form button[type=submit]"), f"rate {label}: the send button is active again")
            check(page.locator(".score-button").first.get_attribute("aria-pressed") == "true", f"rate {label}: the chosen score stays")
            page.wait_for_timeout(1200)
            check(api.count("POST /api/rate") == 1, f"rate {label}: nothing is repeated by itself")
            api.plan["POST /api/rate"] = [(200, {}, {"ok": True})]
            page.click(".rate-form button[type=submit]")
            check(wait_text(page, "#rate-root h2", "Спасибо, оценка учтена"), f"rate {label}: the second press sends the rating", flat(page, "#rate-root"))
            no_errors(errors, f"rate {label}")
        finally:
            ctx.close()
    # a 429, or no answer at all, when the form opens: there is no button here, so the text asks to reload the page
    for label, answer, want in (("429", (429, {}, {"error": {"code": "rate_limited", "message": "Слишком много запросов, повторите позже."}}),
                                 T0 + "Подождите минуту и обновите страницу."),
                                ("no answer", NO_NETWORK, "Сервер не ответил. Проверьте интернет, подождите минуту и обновите страницу.")):
        api = Api(**{"GET /api/rate": [answer]})
        ctx, page, errors = open_ctx(br, base, api)
        try:
            page.goto(base + "/rate.html#t=token-123")
            head, note = "#rate-root h2", "#rate-root p"
            check(wait_text(page, head, "Не удалось открыть форму"), f"rate {label} on the opening -> the title", flat(page, "#rate-root"))
            check(wait_text(page, note, want), f"rate {label} on the opening -> the text", flat(page, note))
            page.wait_for_timeout(1200)
            check(api.count("GET /api/rate") == 1, f"rate {label}: the opening is not repeated by itself")
            no_errors(errors, f"rate open {label}")
        finally:
            ctx.close()


# ---------------------------------------------------------------- ж) the «Спасибо» page
KEY = "ABCDEFGHJKLMNPQRSTUV"          # 20 characters of the alphabet the page accepts
READY = {"status": "ready", "link": "https://max.ru/x_bot?start=AAA", "code": "ABCD-EFGH-JKLM", "bot_name": "Бот"}
PAID = {"status": "paid", "link": "https://max.ru/x_bot?start=AAA"}


def case_spasibo(br, base):
    api = Api(**{"GET /api/rieltor/handoff": [(429, {"Retry-After": "1"}, NGINX_PAGE), (200, {}, READY)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        page.goto(base + f"/spasibo/?n=AV-0123ABCD&r={KEY}")
        check(wait_text(page, "#ho-title", "Оплата получена, ссылка на бота готовится"), "spasibo: 429 in the handoff poll -> the title", flat(page, "#spasibo-handoff"))
        check(wait_text(page, "#ho-lead", POLL_1), "spasibo: 429 in the handoff poll -> the note", flat(page, "#ho-lead"))
        check(page.locator("#ho-link-wrap").is_hidden(), "spasibo: no link before the answer")
        check(wait_text(page, "#ho-code", "ABCD-EFGH-JKLM"), "spasibo: the poll goes on by itself and ends in the link", flat(page, "#spasibo-handoff"))
        check(api.count("GET /api/rieltor/handoff") == 2, "spasibo: two requests, one pause")
        no_errors(errors, "spasibo handoff")
    finally:
        ctx.close()
    api = Api(**{"GET /api/uslugi-site/handoff": [(429, {"Retry-After": "1"}, NGINX_PAGE), (200, {}, PAID)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        page.goto(base + "/spasibo/?n=usl-0123abcd&r=0123456789abcdef0123")
        check(wait_text(page, "#rl-title", "Оплата обрабатывается"), "spasibo usl: 429 in the poll -> the block", flat(page, "#spasibo-rieltor"))
        check(wait_text(page, "#rl-lead", POLL_1), "spasibo usl: 429 in the poll -> the note", flat(page, "#rl-lead"))
        check(wait_text(page, "#rl-title", "Оплата получена"), "spasibo usl: the poll goes on by itself and ends in «Оплата получена»", flat(page, "#spasibo-rieltor"))
        check(api.count("GET /api/uslugi-site/handoff") == 2, "spasibo usl: two requests, one pause")
        no_errors(errors, "spasibo uslugi")
    finally:
        ctx.close()
    # a Retry-After too long for this page: no pause, the text asks to reload the page
    api = Api(**{"GET /api/rieltor/handoff": [(429, {"Retry-After": "500"}, NGINX_PAGE)]})
    ctx, page, errors = open_ctx(br, base, api)
    try:
        page.goto(base + f"/spasibo/?n=AV-0123ABCD&r={KEY}")
        check(wait_text(page, "#ho-lead", T0 + "Подождите 500 секунд и обновите страницу."),
              "spasibo: a long Retry-After -> the text asks to reload the page", flat(page, "#ho-lead"))
        page.wait_for_timeout(1500)
        check(api.count("GET /api/rieltor/handoff") == 1, "spasibo: a long Retry-After -> no pause, one request")
        no_errors(errors, "spasibo long wait")
    finally:
        ctx.close()
    # no answer at all (no network, or a 429 without CORS headers): the same pause, then the poll goes on
    api = Api(**{"GET /api/rieltor/handoff": [NO_NETWORK, (200, {}, READY)]})
    ctx, page, errors = open_ctx(br, base, api)
    short_pauses(ctx)
    try:
        page.goto(base + f"/spasibo/?n=AV-0123ABCD&r={KEY}")
        check(wait_text(page, "#ho-lead", NO_ANSWER_POLL), "spasibo: no answer in the poll -> the note", flat(page, "#ho-lead"))
        check(wait_text(page, "#ho-code", "ABCD-EFGH-JKLM"), "spasibo: the poll goes on by itself after no answer", flat(page, "#spasibo-handoff"))
        check(api.count("GET /api/rieltor/handoff") == 2, "spasibo: two requests, one pause after no answer")
        no_errors(errors, "spasibo no answer")
    finally:
        ctx.close()


CASES = [("а pay window", case_pay_window), ("pay no answer", case_pay_no_answer), ("б vedomost", case_vedomost),
         ("в pdf tables", case_pdf_tables), ("г idk", case_idk), ("д rieltor", case_rieltor), ("е rate", case_rate),
         ("ж spasibo", case_spasibo)]


def main() -> int:
    with Served(None) as served, sync_playwright() as pw:
        br = pw.chromium.launch()
        # the words of the command line choose the cases by a part of the name (debugging); without them all run
        picked = [(n, f) for n, f in CASES if not sys.argv[1:] or any(p in n for p in sys.argv[1:])]
        for name, fn in picked:
            print(f"-- {name}", flush=True)
            try:
                fn(br, served.base)
            except Exception as e:  # a broken case is a failed check, the rest still runs
                check(False, f"{name}: the case did not run: {type(e).__name__}: {str(e)[:160]}")
        br.close()
    ok = sum(1 for passed, _ in RESULTS if passed)
    print(f"TMR-PY status={'ok' if ok == len(RESULTS) else 'fail'} checks={ok}/{len(RESULTS)}")
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
