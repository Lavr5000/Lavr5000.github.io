// Check of the 429 text (assets/too-many-requests.js and its callers). No browser, no network: fetch is replaced.
//   node tests/too_many_requests_check.mjs            (failures and the last line only)
//   node tests/too_many_requests_check.mjs --verbose  (every check and the text the client would see)
// 1) the texts of the shared module, loaded the way the pages load it (a plain script);
// 2) the real assets/order-api.js against a fetch that answers 429 — the HTML page of nginx limit_req and the JSON
//    of the app — and against a request that gets no answer at all;
// 3) every API caller and every page that loads one is wired to the module.
// Last line: TMR status=ok|fail checks=<n>/<n>
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const read = rel => readFileSync(join(root, rel), "utf-8");
const VERBOSE = process.argv.includes("--verbose");
let failures = 0, cases = 0;
// detail is printed on a failure, shown (the text the client would see) in the verbose mode
function check(name, ok, detail = "", shown = "") {
  cases++;
  if (!ok) { failures++; console.log(`FAIL ${name} ${detail}`); }
  else if (VERBOSE) console.log(`ok   ${name}${shown ? `  ->  «${shown}»` : ""}`);
}
const isText = value => typeof value === "string" && /[А-Яа-яЁё]/.test(value);
const eq = (name, got, want) => check(name, got === want, `(got ${JSON.stringify(got)}, want ${JSON.stringify(want)})`, isText(got) ? got : "");

const T0 = "Слишком много запросов подряд. ";
const AGAIN = T0 + "Подождите минуту и нажмите ещё раз.";

// ---------------------------------------------------------------- 1) the shared module as a plain script
const win = {};
const sandbox = { window: win, console };
vm.createContext(sandbox);
vm.runInContext(read("assets/too-many-requests.js"), sandbox);
const T = win.AIVibesTooManyRequests;
check("the script publishes window.AIVibesTooManyRequests", !!T && typeof T.message === "function");
// a fetch Response seen through its status, headers and parsed body
const R = (status, headers = {}, body = {}) => ({ status, headers: { get: name => headers[name] || "" }, data: body });

eq("no Retry-After -> a minute", T.message(R(429, {}, {})), AGAIN);
eq("nginx HTML 429 + Retry-After 7", T.message(R(429, { "Retry-After": "7" }, {})), T0 + "Подождите 7 секунд и нажмите ещё раз.");
eq("Retry-After 1", T.message(R(429, { "Retry-After": "1" }, {})), T0 + "Подождите 1 секунду и нажмите ещё раз.");
eq("Retry-After 21", T.message(R(429, { "Retry-After": "21" }, {})), T0 + "Подождите 21 секунду и нажмите ещё раз.");
eq("Retry-After 22", T.message(R(429, { "Retry-After": "22" }, {})), T0 + "Подождите 22 секунды и нажмите ещё раз.");
eq("Retry-After 89 stays in seconds", T.message(R(429, { "Retry-After": "89" }, {})), T0 + "Подождите 89 секунд и нажмите ещё раз.");
eq("Retry-After 95 -> the same, in seconds", T.message(R(429, { "Retry-After": "95" }, {})), T0 + "Подождите 95 секунд и нажмите ещё раз.");
eq("Retry-After 120 -> the same, in seconds", T.message(R(429, { "Retry-After": "120" }, {})), T0 + "Подождите 120 секунд и нажмите ещё раз.");
eq("retry_after of the body wins", T.message(R(429, { "Retry-After": "7" }, { retry_after: 12 })), T0 + "Подождите 12 секунд и нажмите ещё раз.");
eq("an unreadable header -> a minute", T.message(R(429, { "Retry-After": "soon" }, {})), AGAIN);
eq("retry_after 0 is no wait", T.message(R(429, {}, { retry_after: 0 })), AGAIN);
const in45 = new Date(Date.now() + 45000).toUTCString();
check("Retry-After as a date", T.retryAfterSeconds(R(429, { "Retry-After": in45 }, {})) === 45, String(T.retryAfterSeconds(R(429, { "Retry-After": in45 }, {}))));
// the Error that the order forms throw (apiError): {status, data, retryAfter}
eq("the Error of an order form", T.message({ status: 429, data: {}, retryAfter: 7 }, undefined, { poll: true }),
   T0 + "Подождите 7 секунд — статус заказа обновится сам.");
eq("poll without a header", T.message(R(429, {}, {}), undefined, { poll: true }), T0 + "Подождите минуту — статус заказа обновится сам.");
eq("other words after the wait", T.message(R(429, {}, {}), undefined, { again: "обновите страницу" }), T0 + "Подождите минуту и обновите страницу.");

// what is the throttle and what is not
const app = { error_code: "rate_limited", message: "rate_limited" };
const nginxJson = { error: { code: "rate_limited", message: "Слишком много запросов, повторите позже.", status: 429 } };
const cap = { error_code: "daily_cap", message: "Сегодня лимит заказов исчерпан. Попробуйте завтра." };
check("app rate_limited", T.isRateLimit(R(429, {}, app)));
check("nginx JSON", T.isRateLimit(R(429, {}, nginxJson)));
check("nginx HTML (empty body)", T.isRateLimit(R(429, {}, {})));
check("realtor API {error: 'rate_limited'}", T.isRateLimit(R(429, {}, { error: "rate_limited" })));
check("a 429 with another code and its own text is not the throttle", !T.isRateLimit(R(429, {}, cap)));
check("a 429 with another code and no text is shown as the throttle", T.isRateLimit(R(429, {}, { error_code: "x" })));
check("not 429", !T.isRateLimit(R(500, {}, app)) && !T.isRateLimit(R(200, {}, app)));
check("no response object", !T.isRateLimit(undefined, {}) && !T.isRateLimit(null) && !T.isRateLimit({ ok: true }));

// no answer at all (no network, or a 429 without CORS headers)
const lost = T.noAnswer();
check("no answer: status 0 and its own code", lost.status === 0 && lost.errorCode === T.NO_ANSWER && T.isNoAnswer(lost));
eq("no answer: text", lost.message, "Сервер не ответил. Проверьте интернет, подождите минуту и нажмите ещё раз.");
eq("no answer: text of a poll", T.noAnswerMessage({ poll: true }), "Сервер не ответил. Подождите минуту — статус заказа обновится сам.");
eq("no answer: no options -> the text of the error", T.noAnswerMessage(), lost.message);
eq("no answer: other words after the wait", T.noAnswerMessage({ again: "обновите страницу" }), "Сервер не ответил. Проверьте интернет, подождите минуту и обновите страницу.");
eq("no answer: the pay forms name the way around", T.noAnswerMessage({ manual: true }),
   "Сервер не ответил. Проверьте интернет, подождите минуту и нажмите ещё раз. Не получится — напишите нам, оформим заказ вручную.");

// the pause of a status poll
eq("pause: Retry-After", T.pauseMs({ status: 429, data: {}, retryAfter: 7 }), 7000);
eq("pause: no header -> a minute", T.pauseMs({ status: 429, data: {} }), 60000);
eq("pause: no answer -> a minute", T.pauseMs(lost), 60000);
eq("pause: too long -> none (the text is shown)", T.pauseMs({ status: 429, data: {}, retryAfter: 500 }), 0);
eq("pause: the daily cap is not waited", T.pauseMs({ status: 429, data: cap, retryAfter: 30 }), 0);
eq("pause: any other error", T.pauseMs(new Error("x")), 0);

// ---------------------------------------------------------------- 2) the real order-api.js, fetch replaced
const { apiError, TMR } = await import("../assets/order-api.js");
check("order-api.js reads the same module", TMR === globalThis.AIVibesTooManyRequests && typeof apiError === "function");
const realFetch = globalThis.fetch;
const withFetch = async (impl, fn) => { globalThis.fetch = impl; try { return await fn(); } finally { globalThis.fetch = realFetch; } };
const NGINX_PAGE = "<html><head><title>429 Too Many Requests</title></head><body><center><h1>429 Too Many Requests</h1></center></body></html>";
const response = (status, headers, text) => () => Promise.resolve(new Response(text, { status, headers }));
const call = async (path) => {
  const res = await fetch(`https://api.ai-vibes.ru${path}`, { method: "POST" });
  const data = await res.json().catch(() => ({}));
  return apiError(res, data, path);
};
const PATHS = ["/api/orders", "/api/upload", "/api/orders/pay", "/api/status", "/api/idk/submit"];
const seen = err => (err && err.message) || "";  // what the client is shown
for (const path of PATHS) {
  await withFetch(response(429, { "Retry-After": "7", "Content-Type": "text/html" }, NGINX_PAGE), async () => {
    const err = await call(path);
    check(`${path}: nginx page + Retry-After 7`, err.status === 429 && err.message === T0 + "Подождите 7 секунд и нажмите ещё раз."
          && err.retryAfter === 7 && T.pauseMs(err) === 7000, `(${err.message})`, seen(err));
  });
  await withFetch(response(429, { "Content-Type": "text/html" }, NGINX_PAGE), async () => {
    const err = await call(path);
    check(`${path}: nginx page without a header`, err.message === AGAIN && T.pauseMs(err) === 60000, `(${err.message})`, seen(err));
  });
}
await withFetch(response(429, { "Content-Type": "application/json" }, JSON.stringify(app)), async () => {
  const err = await call("/api/orders");
  check("the app's rate_limited JSON", err.errorCode === "rate_limited" && err.message === AGAIN, `(${err.message})`, seen(err));
});
await withFetch(response(429, { "Content-Type": "application/json", "Retry-After": "7" }, JSON.stringify(nginxJson)), async () => {
  const err = await call("/api/orders");
  check("nginx JSON + Retry-After 7", err.message === T0 + "Подождите 7 секунд и нажмите ещё раз.", `(${err.message})`, seen(err));
});
await withFetch(response(429, { "Content-Type": "application/json" }, JSON.stringify(cap)), async () => {
  const err = await call("/api/orders");
  check("the daily cap keeps the text of the server", err.message === cap.message && err.errorCode === "daily_cap" && T.pauseMs(err) === 0, `(${err.message})`, seen(err));
});
// the other answers of apiError() are not touched
await withFetch(response(409, { "Content-Type": "application/json" }, JSON.stringify({ error_code: "order_duplicate", retry_after: 10 })), async () => {
  const err = await call("/api/orders");
  check("409 order_duplicate as before", err.message === "Заявка уже отправлена. Подождите 10 сек. и обновите страницу.", `(${err.message})`, seen(err));
});
await withFetch(response(413, { "Content-Type": "application/html" }, ""), async () => {
  const err = await call("/api/orders");
  check("413 as before", err.message === "Слишком большой запрос. Сократите текст в полях формы.", `(${err.message})`, seen(err));
});
await withFetch(response(500, { "Content-Type": "application/json" }, JSON.stringify({ error_code: "server_error", message: "server_error" })), async () => {
  const err = await call("/api/orders");
  check("500 as before", err.status === 500 && err.message === "server_error", `(${err.message})`, seen(err));
});
// a request without an answer, the way the order flows wrap fetch
const api = async (path) => {
  const res = await fetch(`https://api.ai-vibes.ru${path}`, { method: "POST" }).catch(TMR.noAnswer);
  if (TMR.isNoAnswer(res)) throw res;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw apiError(res, data, path);
  return data;
};
await withFetch(() => Promise.reject(new TypeError("Failed to fetch")), async () => {
  const err = await api("/api/orders").catch(e => e);
  check("no answer: its own text, not «Failed to fetch»", TMR.isNoAnswer(err) && err.message === lost.message && err.status === 0, `(${err && err.message})`, seen(err));
});
await withFetch(response(200, { "Content-Type": "application/json" }, JSON.stringify({ ok: true })), async () => {
  check("a good answer passes", JSON.stringify(await api("/api/orders")) === '{"ok":true}');
});

// ---------------------------------------------------------------- 3) the wiring of the callers and the pages
const has = (rel, re) => re.test(read(rel));
for (const [rel, re] of [
  ["assets/order-flow.js", /too-many-requests\.js\?v=/],
  ["assets/order-api.js", /too-many-requests\.js\?v=/],
  ["rate.js", /too-many-requests\.js\?v=/],
  ["assets/pay.js", /AIVibesTooManyRequests/],
  ["rieltor/rieltor.js", /AIVibesTooManyRequests/],
  ["assets/spasibo.js", /AIVibesTooManyRequests/],
]) check(`${rel} loads the module`, has(rel, re));
for (const rel of ["pdf-tables-order.js", "idk-order.js"]) {
  check(`${rel} takes TMR from order-api.js`, has(rel, /import \{[^}]*\bTMR\b[^}]*\} from '\.\/assets\/order-api\.js\?v=/));
}
// a plain script is read through the global: the module must be loaded before it
for (const [rel, reader] of [
  ["index.html", /\/assets\/pay\.js\?v=/], ["products.html", /\/assets\/pay\.js\?v=/],
  ["rieltor/index.html", /\/rieltor\/rieltor\.js\?v=/], ["spasibo/index.html", /\/assets\/spasibo\.js(\?v=)?/],
]) {
  const src = read(rel);
  const at = src.search(/<script defer src="\/assets\/too-many-requests\.js\?v=[^"]+"><\/script>/);
  check(`${rel}: the module is loaded before its reader`, at !== -1 && src.search(reader) > at);
}
for (const [rel, re] of [["rate.html", /src="\/?rate\.js\?v=/], ["id-komplekt.html", /src="\/idk-status\.js\?v=/],
                         ["products.html", /src="\/(pdf-tables-dialog|vedomost-dialog)\.js\?v=/]]) {
  check(`${rel}: the changed modules are loaded with a new version`, has(rel, re));
}

console.log(`TMR status=${failures ? "fail" : "ok"} checks=${cases - failures}/${cases}`);
process.exit(failures ? 1 : 0);
