/* AI Vibes — one clear text for the HTTP 429 answer of the API ("too many requests in a row").
 * Loaded on the pages as a plain script (<script defer src="/assets/too-many-requests.js?v=...">) and imported by the
 * module flows; every API caller reads window.AIVibesTooManyRequests:
 *   isRateLimit(res, data)        — the 429 of the request-rate limit (nginx limit_req or the app's rate_limited)
 *   retryAfterSeconds(res, data)  — how long to wait: retry_after of the body, then the Retry-After header (s or a date)
 *   message(res, data, options)   — the text; options.poll: "the order status will refresh by itself",
 *                                   options.again: the words after "and ..." (default "press once more")
 *   noAnswer(), noAnswerMessage(options), isNoAnswer(err) — the request got no answer at all; options of the text:
 *                                   poll, again as above; manual: the way around is named too ("write to us")
 *   pauseMs(err)                  — how long a status poll waits after such an error; 0 = do not wait, show the text
 * `res` is a fetch Response, or {status, headers?, body|data}, or the Error of an order form (.status, .data, .retryAfter).
 * A 429 with another code AND its own server text (the daily cap: "Сегодня лимит заказов исчерпан") keeps that text.
 * Nothing here repeats a request: an order or a payment is sent again only by the user's press;
 * the read-only status poll (GET /api/status) waits pauseMs() and goes on, so a paid order never looks lost.
 * A 429 that nginx makes without CORS headers cannot be read in the browser (fetch rejects): the caller gets the
 * "no answer" error instead, with its own clear text. */
(function (root) {
  'use strict';
  var STATUS = 429;
  var CODE = 'rate_limited';
  var NO_ANSWER = 'no_answer';
  var DEFAULT_SECONDS = 60;       // no Retry-After: "wait a minute"
  var MAX_PAUSE_SECONDS = 120;    // a longer wait is only shown as the text, a poll is not kept waiting
  var NO_ANSWER_TEXT = 'Сервер не ответил. Проверьте интернет, подождите минуту и нажмите ещё раз.';
  var NO_ANSWER_POLL = 'Сервер не ответил. Подождите минуту — статус заказа обновится сам.';
  var NO_ANSWER_MANUAL = ' Не получится — напишите нам, оформим заказ вручную.'; // the pay forms: the way around stays

  function whole(value) {
    var n = Math.floor(Number(value));
    return isFinite(n) && n > 0 ? n : 0;
  }

  // Russian plural: 1 секунда, 2 секунды, 5 секунд, 21 секунда, 111 секунд
  function pluralRu(n, one, few, many) {
    var m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return one;
    if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
    return many;
  }

  // the parsed body of the answer: given explicitly, or kept on `res` itself (.data / .body)
  function bodyOf(res, data) {
    if (data !== undefined && data !== null) return data;
    return (res && (res.data || res.body)) || {};
  }

  function header(res, name) {
    try { return (res && res.headers && res.headers.get(name)) || ''; } catch (e) { return ''; }
  }

  // the body shapes are {error_code, message} (the app) and {error: {code, message}} or {error: "code"} (nginx, the realtor API)
  function errorCode(body) {
    var e = body.error;
    return String(body.error_code || (typeof e === 'string' ? e : (e && e.code) || '') || '');
  }

  function serverText(body) {
    var e = body.error;
    var m = body.message || (e && typeof e === 'object' && e.message);
    return typeof m === 'string' ? m.trim() : '';
  }

  function retryAfterSeconds(res, data) {
    var wait = whole(bodyOf(res, data).retry_after);
    if (!wait && res) wait = whole(res.retryAfter);
    if (!wait) wait = whole(header(res, 'Retry-After'));
    if (!wait) wait = whole(Math.ceil((Date.parse(header(res, 'Retry-After')) - Date.now()) / 1000));
    return wait > 0 ? wait : 0;
  }

  // The throttle: the app's rate_limited, or any 429 without its own code and text (nginx limit_req answers with HTML).
  function isRateLimit(res, data) {
    if (!res || Number(res.status) !== STATUS) return false;
    var body = bodyOf(res, data);
    var code = errorCode(body);
    return code === CODE || code === '' || !serverText(body);
  }

  function waitText(seconds) {
    return 'Подождите ' + seconds + ' ' + pluralRu(seconds, 'секунду', 'секунды', 'секунд');
  }

  function message(res, data, options) {
    var opts = options || {};
    var seconds = retryAfterSeconds(res, data);
    var wait = seconds ? waitText(seconds) : 'Подождите минуту';
    var tail = opts.poll ? ' — статус заказа обновится сам.' : ' и ' + (opts.again || 'нажмите ещё раз') + '.';
    return 'Слишком много запросов подряд. ' + wait + tail;
  }

  function noAnswer() {
    var err = new Error(NO_ANSWER_TEXT);
    err.status = 0;
    err.errorCode = NO_ANSWER;
    return err;
  }

  function noAnswerMessage(options) {
    var opts = options || {};
    if (opts.poll) return NO_ANSWER_POLL;
    return 'Сервер не ответил. Проверьте интернет, подождите минуту и ' + (opts.again || 'нажмите ещё раз') + '.'
      + (opts.manual ? NO_ANSWER_MANUAL : '');
  }

  function isNoAnswer(err) {
    return !!err && err.errorCode === NO_ANSWER;
  }

  // 429: Retry-After (else a minute); no answer: a minute. Longer than MAX_PAUSE_SECONDS, or any other error: 0.
  function pauseMs(err) {
    var seconds = 0;
    if (isNoAnswer(err)) seconds = DEFAULT_SECONDS;
    else if (isRateLimit(err, err && err.data)) seconds = retryAfterSeconds(err, err && err.data) || DEFAULT_SECONDS;
    return seconds > 0 && seconds <= MAX_PAUSE_SECONDS ? seconds * 1000 : 0;
  }

  root.AIVibesTooManyRequests = {
    STATUS: STATUS,
    CODE: CODE,
    NO_ANSWER: NO_ANSWER,
    DEFAULT_SECONDS: DEFAULT_SECONDS,
    MAX_PAUSE_SECONDS: MAX_PAUSE_SECONDS,
    isRateLimit: isRateLimit,
    retryAfterSeconds: retryAfterSeconds,
    message: message,
    noAnswer: noAnswer,
    noAnswerMessage: noAnswerMessage,
    isNoAnswer: isNoAnswer,
    pauseMs: pauseMs
  };
})(typeof window !== 'undefined' ? window : globalThis);
