// assets/order-flow.js — shared order+payment engine for the vedomost dialog (products.html) and nakladnaya.html.
// Usage: import { initOrderFlow } from './assets/order-flow.js'; initOrderFlow(config);
// All DOM queries and state variables live INSIDE initOrderFlow() for module isolation.
//
// Static imports: API_ORIGIN, PAYMENT_ALLOWED_HOSTS, isValidPaymentUrl from vedomost.config.js
// (shared infra constants — NOT the PAYMENT_ENABLED flag, which comes from config.paymentEnabled).
// Note: the config file is named vedomost.config.js for historical reasons; it is shared infra.
// Dynamic import: textlayer-check.js is loaded ONLY when config.checkTextLayer === true,
// so nakladnaya (checkTextLayer:false) never pulls in that dependency.

import {
  API_ORIGIN,
  PAYMENT_ALLOWED_HOSTS,
  isValidPaymentUrl
} from '../vedomost.config.js?v=vedomost-v3-2026-10';
// the shared text of the 429 answer (nginx limit_req, the app's rate_limited) and of a request without an answer
import './too-many-requests.js?v=20261129-429';

const TMR = globalThis.AIVibesTooManyRequests;
const MAX_RATE_LIMIT_PAUSES = 5; // status poll: so many 429 answers in a row are waited out, then the usual error

const MAX_SIZE = 200 * 1024 * 1024;  // matches backend WEBINTAKE_MAX_FILE_SIZE_BYTES=209715200 (1G preflight large-PDF intake)

// --- 13.11: one Idempotency-Key per form content until a final answer ---------------------------------
// A network error / 5xx / timeout keeps the key, so the user's retry recovers the SAME order; 2xx or a 4xx
// (except idempotency_in_progress) ends it; another form content gets a new key.
const IDEM_STORE = 'aiv-order-idem';
function newIdemKey() {
  if (globalThis.crypto && crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  const h = Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
function idemKeyFor(fingerprint) {
  try {
    const saved = JSON.parse(sessionStorage.getItem(IDEM_STORE) || 'null');
    if (saved && saved.fp === fingerprint && saved.key) return saved.key;
  } catch (_) { /* storage is optional */ }
  const key = newIdemKey();
  try { sessionStorage.setItem(IDEM_STORE, JSON.stringify({ fp: fingerprint, key })); } catch (_) { /* optional */ }
  return key;
}
function idemSettled(err) {
  // err undefined = success; err.status undefined = network/timeout -> keep the key for the retry
  if (err && (!err.status || err.status >= 500 || err.errorCode === 'idempotency_in_progress')) return;
  try { sessionStorage.removeItem(IDEM_STORE); } catch (_) { /* storage is optional */ }
}
// App errors are {error_code, message, retry_after}; nginx ones are {error: {code, message}} + Retry-After.
function apiError(res, data, path = '') {
  const code = data.error_code || (data.error && data.error.code) || '';
  const wait = Number(data.retry_after || res.headers.get('Retry-After')) || 0;
  const message = data.message || (data.error && data.error.message) || '';
  let text = message || 'Ошибка запроса.';
  if (res.status === 409 && code === 'order_duplicate') {
    text = `Заявка уже отправлена. Подождите ${wait || 10} сек. и обновите страницу.`;
  } else if (TMR.isRateLimit(res, data)) {
    // the 429 of the request-rate limit: the HTML page of nginx limit_req (with or without Retry-After)
    // and the app's rate_limited — one clear text, the wait is taken from Retry-After
    text = TMR.message(res, data);
  } else if (res.status === 413 && !path.startsWith('/api/upload')) {
    text = 'Слишком большой запрос. Сократите текст в полях формы.';
  } else if (wait) {
    text += ` Повторите через ${wait} сек.`;
  }
  // .retryAfter (seconds) is read by TMR.message()/pauseMs() when a status poll has to wait out the 429
  return Object.assign(new Error(text), { status: res.status, errorCode: code, data, retryAfter: TMR.retryAfterSeconds(res, data) });
}

// config contract (all fields required unless noted):
//   product            string | null     — null => product field is NOT sent in /api/orders
//   consentVersion     string
//   paymentEnabled     boolean           — gates: pay-link, free-quota indicator, awaiting_payment poll-stop
//   stages             string[]
//   failedStages       string[]          — stages shown when stage === 'failed'
//   labels             { [stage]: string }
//   ratingReasonLabels { [reason]: string }
//   ratingTitle        string
//   maxPollAttempts    number
//   payButtonText      string
//   checkTextLayer     boolean
//   noTextMessage      string            — used only when checkTextLayer === true (else '')
//   consentError       string
//   hasOptin           boolean
//   uploadMessage      (paymentRequired: boolean) => string
//   sourceViewLabels   string[]
//   awaitingFallbackMessage string       — shown at awaiting_payment when no valid URL yet
// optional (vedomost in the catalog dialog, PO 26.10 Р-4; nakladnaya passes none of them):
//   root               Element           — container of the form; queries stay inside it (default: document)
//   onPayClick         (orderToken) => void — the user follows the payment link (lock the dialog, keep the token)
//   onStage            (stage) => void   — every status the order shows (a stored token is dropped at the end)
// Returns { resume(orderToken) } — picks the order status up again after the return from the bank.

export function initOrderFlow(config) {
  const root = config.root || document;
  // --- Init-validation: fail-closed if required DOM is missing ---
  const REQUIRED_IDS = ['orderForm', 'file', 'email', 'consent', 'submitBtn', 'message', 'status', 'removeFile'];
  for (const id of REQUIRED_IDS) {
    if (!root.querySelector(`#${id}`)) {
      console.error(`[order-flow] Required element #${id} not found — aborting init.`);
      return null;
    }
  }
  if (!root.querySelector('.upload-zone')) {
    console.error('[order-flow] Required element .upload-zone not found — aborting init.');
    return null;
  }
  if (!root.querySelector('.upload-zone__file')) {
    console.error('[order-flow] Required element .upload-zone__file not found — aborting init.');
    return null;
  }
  if (config.hasOptin && !root.querySelector('#optin')) {
    console.error('[order-flow] config.hasOptin is true but #optin not found — aborting init.');
    return null;
  }

  // --- DOM refs ---
  const form = root.querySelector('#orderForm');
  const fileInput = root.querySelector('#file');
  const uploadZone = root.querySelector('.upload-zone');
  const fileNameBox = root.querySelector('.upload-zone__file');
  const removeFileBtn = root.querySelector('#removeFile');
  const emailInput = root.querySelector('#email');
  const websiteInput = root.querySelector('#website');
  const consentInput = root.querySelector('#consent');
  const optinInput = config.hasOptin ? root.querySelector('#optin') : null;
  const submitBtn = root.querySelector('#submitBtn');
  const message = root.querySelector('#message');
  const statusBox = root.querySelector('#status');

  function setMessage(text, kind = '') {
    message.textContent = text;
    message.className = `notice ${kind}`.trim();
  }

  // --- Status stages + client-only per-stage processing timer (CSP- and a11y-safe) ---
  const TICKING_STAGES = ['queued', 'parsing'];
  let timerHandle = null;
  let stageStartedAt = 0;
  let activeStage = '';
  let activeMessage = '';
  let activePaymentUrl = null;
  let activeElapsedEl = null;
  let activeCanRate = false;
  let activeOrderToken = '';
  let activeFreeRemaining = null;
  let activeQueuePosition = null; // W5: orders ahead in the queue (null = unknown/not queued)
  let activeEtaSeconds = null;    // W5: projected wait in seconds (null = can't estimate)
  let lastQueuedRenderKey = null; // W5: position|eta last rendered, to refresh only on change
  let ratingSubmitted = false;
  const stageDurations = {}; // completed ticking stage -> ms

  function formatElapsed(ms) {
    const total = Math.max(0, Math.round(ms / 1000));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return m > 0 ? `${m} мин ${s} сек` : `${s} сек`;
  }

  // W5 — Russian plural for the queue-position noun ("документ / документа / документов").
  function pluralRu(n, one, few, many) {
    const m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return one;
    if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
    return many;
  }

  // W5 — ETA is an estimate, never a promise: round UP to whole minutes (never "0 мин"),
  // cap the long tail so we don't pin a precise large number. Returns null when unknowable.
  function formatQueueEta(seconds) {
    if (typeof seconds !== 'number' || !isFinite(seconds) || seconds <= 0) return null;
    const mins = Math.max(1, Math.ceil(seconds / 60));
    return mins > 20 ? 'более 20 минут' : `≈ ${mins} мин`;
  }

  function stopStatusTimer() {
    if (timerHandle) { clearInterval(timerHandle); timerHandle = null; }
  }

  function tickElapsed() {
    if (activeElapsedEl && TICKING_STAGES.includes(activeStage)) {
      activeElapsedEl.textContent = formatElapsed(Date.now() - stageStartedAt);
    }
  }

  function buildVisible(stage) {
    if (stage === 'failed') return config.failedStages;
    if (config.stages.includes(stage)) return config.stages;
    return [...config.stages.slice(0, -1), stage]; // defensive: unknown stage shown as current
  }

  // Structural render — runs ONLY on stage change (or a payment-url change at the same stage),
  // so #status[aria-live] is not rebuilt every tick and the paid payment link stays stable.
  function renderStatusStructure(stage, apiMessage = '', paymentUrl = null) {
    statusBox.innerHTML = '';
    activeElapsedEl = null;
    const visible = buildVisible(stage);
    const activeIndex = visible.indexOf(stage);
    visible.forEach((item, index) => {
      const row = document.createElement('div');
      row.className = `line ${index <= activeIndex ? 'on' : ''}`.trim();
      const dot = document.createElement('span');
      dot.className = 'dot';
      const label = document.createElement('span');
      label.className = 'line-label';
      label.textContent = config.labels[item] || 'Статус обновляется';
      row.append(dot, label);
      const elapsed = document.createElement('span');
      elapsed.className = 'elapsed';
      elapsed.setAttribute('aria-hidden', 'true'); // keep the ticking time out of the live region
      if (index < activeIndex && stageDurations[item] != null) {
        elapsed.textContent = formatElapsed(stageDurations[item]);
      } else if (index === activeIndex && TICKING_STAGES.includes(item)) {
        elapsed.textContent = formatElapsed(Date.now() - stageStartedAt);
        activeElapsedEl = elapsed;
      }
      row.append(elapsed);
      statusBox.append(row);
    });
    if (config.paymentEnabled && typeof activeFreeRemaining === 'number') {
      const quota = document.createElement('p');
      quota.className = 'free-quota';
      quota.textContent = `Бесплатных генераций осталось: ${activeFreeRemaining}`;
      statusBox.append(quota);
    }
    // W5 — queue visibility. While the order is still working (queued/parsing) tell the
    // user they don't have to keep the tab open; when queued, also show how many are ahead
    // and the (estimated) wait. Position/ETA are hidden when unknown so nothing bogus shows.
    if (TICKING_STAGES.includes(stage)) {
      if (stage === 'queued') {
        const eta = formatQueueEta(activeEtaSeconds);
        if (typeof activeQueuePosition === 'number' && activeQueuePosition >= 1) {
          const pos = document.createElement('p');
          pos.className = 'queue-info';
          const word = pluralRu(activeQueuePosition, 'документ', 'документа', 'документов');
          pos.textContent = `Перед вами в очереди: ${activeQueuePosition} ${word}`;
          if (eta) pos.textContent += ` · ориентировочно ${eta}`;
          statusBox.append(pos);
        } else if (eta) {
          const etaEl = document.createElement('p');
          etaEl.className = 'queue-info';
          etaEl.textContent = `Ориентировочное время обработки: ${eta}`;
          statusBox.append(etaEl);
        }
        lastQueuedRenderKey = `${activeQueuePosition}|${activeEtaSeconds}`;
      }
      const note = document.createElement('p');
      note.className = 'queue-note';
      note.textContent = 'Готовая ведомость придёт на email — это окно можно закрыть.';
      statusBox.append(note);
    }
    if (apiMessage) setMessage(apiMessage, stage === 'failed' ? 'bad' : 'ok');
    if (stage === 'awaiting_payment' && config.paymentEnabled) {
      // Protect against null/non-string before passing to validator (round-2 #1)
      const hasValidPayUrl = typeof paymentUrl === 'string' && isValidPaymentUrl(paymentUrl, PAYMENT_ALLOWED_HOSTS);
      if (hasValidPayUrl) {
        // Provider host is intentionally not in CSP connect-src: this is a user redirect, not fetch/iframe/SDK.
        const pay = document.createElement('a');
        pay.className = 'pay';
        pay.href = paymentUrl;
        pay.rel = 'noopener noreferrer';
        // Redirect in same tab (no target attribute), per spec §3
        pay.textContent = config.payButtonText;
        if (config.onPayClick) pay.addEventListener('click', () => config.onPayClick(activeOrderToken));
        statusBox.append(pay);
      } else if (paymentUrl) {
        // URL present but invalid host — show error message
        setMessage('Ссылка на оплату недоступна, свяжитесь с менеджером.', 'bad');
      } else {
        // No URL yet — show fallback message, polling continues
        setMessage(config.awaitingFallbackMessage, 'ok');
      }
    }
  }

  function setStage(stage, apiMessage = '', paymentUrl = null, canRate = false, orderToken = '') {
    if (config.onStage) config.onStage(stage);
    activeCanRate = canRate === true;
    if (orderToken) activeOrderToken = orderToken;
    // Monotonic guard: ignore a known stage that moves backwards (failed always wins)
    if (stage !== 'failed' && config.stages.includes(stage) && config.stages.includes(activeStage)
        && config.stages.indexOf(stage) < config.stages.indexOf(activeStage)) {
      return;
    }
    if (stage === activeStage) { // repeat poll: no structural rebuild, but apply message/payment changes
      // W5: the queue drains over time, so re-render when position/ETA changed at the same stage.
      const queuedChanged = stage === 'queued'
        && `${activeQueuePosition}|${activeEtaSeconds}` !== lastQueuedRenderKey;
      if (paymentUrl !== activePaymentUrl) {
        activePaymentUrl = paymentUrl;
        activeMessage = apiMessage;
        renderStatusStructure(stage, apiMessage, paymentUrl);
      } else if (queuedChanged) {
        renderStatusStructure(stage, apiMessage, paymentUrl);
      } else if (apiMessage && apiMessage !== activeMessage) {
        activeMessage = apiMessage;
        setMessage(apiMessage, stage === 'failed' ? 'bad' : 'ok');
      }
      tickElapsed();
      renderInlineRatingWidget();
      return;
    }
    if (TICKING_STAGES.includes(activeStage)) {
      stageDurations[activeStage] = Date.now() - stageStartedAt; // record duration for ticking stages only
    }
    activeStage = stage;
    activeMessage = apiMessage;
    activePaymentUrl = paymentUrl;
    stageStartedAt = Date.now();
    renderStatusStructure(stage, apiMessage, paymentUrl);
    renderInlineRatingWidget();
    if (TICKING_STAGES.includes(stage)) {
      if (!timerHandle) timerHandle = setInterval(tickElapsed, 1000);
    } else {
      stopStatusTimer(); // pause on awaiting_payment / delivered / failed
    }
  }

  function startProcessing(msg) {
    stopStatusTimer();
    activeStage = '';
    activeMessage = '';
    activePaymentUrl = null;
    activeElapsedEl = null;
    activeCanRate = false;
    activeOrderToken = '';
    activeFreeRemaining = null;
    activeQueuePosition = null;
    activeEtaSeconds = null;
    lastQueuedRenderKey = null;
    ratingSubmitted = false;
    for (const k of Object.keys(stageDurations)) delete stageDurations[k];
    stageStartedAt = Date.now();
    setStage('queued', msg); // set the initial stage before any tick → no blank render
  }

  async function readMagic(file) {
    const bytes = new Uint8Array(await file.slice(0, 5).arrayBuffer());
    return String.fromCharCode(...bytes);
  }

  async function validateFile(file) {
    if (!file) throw new Error('Выберите один PDF-файл.');
    if (file.size > MAX_SIZE) throw new Error('Файл не принят: размер больше ' + Math.round(MAX_SIZE / (1024 * 1024)) + ' МБ.');
    if (await readMagic(file) !== '%PDF-') throw new Error('Файл не принят: это не PDF.');
    if (config.checkTextLayer) {
      // Dynamic import: only loaded for pages that need text-layer validation (e.g. vedomost).
      // nakladnaya (checkTextLayer:false) never loads this module.
      setMessage('Проверяем текстовый слой PDF...');
      const { checkTextLayer } = await import('./textlayer-check.js');
      const textLayer = await checkTextLayer(file, { maxPages: 5, minChars: 40 });
      if (!textLayer.ok) {
        const err = new Error(config.noTextMessage);
        err.verbatim = true;
        throw err;
      }
    }
  }

  async function api(path, options = {}) {
    // a request without an answer (no network, or an answer the browser could not read — a 429 without CORS headers)
    // gets its own clear error instead of «Failed to fetch»; the idempotency key is kept for it, as for a network error
    const res = await fetch(`${API_ORIGIN}${path}`, options).catch(TMR.noAnswer);
    if (TMR.isNoAnswer(res)) throw res;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw apiError(res, data, path);
    return data;
  }

  function updateInlineRatingSubmit(submitEl, score, reason) {
    submitEl.disabled = !(score === 1 || (score === -1 && reason));
  }

  function renderInlineRatingForm(box) {
    const ratingReasonLabels = config.ratingReasonLabels;
    const ratingReasons = Object.keys(ratingReasonLabels);
    let selectedScore = null;
    let selectedReason = '';
    box.innerHTML = '';
    const ratingForm = document.createElement('form');
    ratingForm.className = 'inline-rating__form';
    const titleEl = document.createElement('p');
    titleEl.className = 'inline-rating__title';
    titleEl.textContent = config.ratingTitle;
    const scoreRow = document.createElement('div');
    scoreRow.className = 'inline-rating__scores';
    const up = document.createElement('button');
    up.type = 'button';
    up.className = 'inline-rating__score';
    up.textContent = 'Да, всё верно';
    up.setAttribute('aria-pressed', 'false');
    const down = document.createElement('button');
    down.type = 'button';
    down.className = 'inline-rating__score';
    down.textContent = 'Есть замечания';
    down.setAttribute('aria-pressed', 'false');
    scoreRow.append(up, down);

    const reasons = document.createElement('div');
    reasons.className = 'inline-rating__reasons';
    reasons.hidden = true;
    const reasonTitle = document.createElement('p');
    reasonTitle.className = 'inline-rating__label';
    reasonTitle.textContent = 'Что именно не подошло?';
    reasons.append(reasonTitle);
    ratingReasons.forEach(reason => {
      const reasonLabel = document.createElement('label');
      reasonLabel.className = 'inline-rating__reason';
      const input = document.createElement('input');
      input.type = 'radio';
      input.name = 'inline-rating-reason';
      input.value = reason;
      const text = document.createElement('span');
      text.textContent = ratingReasonLabels[reason];
      input.addEventListener('change', () => {
        selectedReason = reason;
        updateInlineRatingSubmit(submitBtn2, selectedScore, selectedReason);
      });
      reasonLabel.append(input, text);
      reasons.append(reasonLabel);
    });

    const commentLabel = document.createElement('label');
    commentLabel.className = 'inline-rating__comment';
    commentLabel.hidden = true;
    const commentText = document.createElement('span');
    commentText.className = 'inline-rating__label';
    commentText.textContent = 'Комментарий';
    const comment = document.createElement('textarea');
    comment.rows = 3;
    comment.maxLength = 2000;
    comment.placeholder = 'Коротко опишите, что проверить';
    commentLabel.append(commentText, comment);

    const submitBtn2 = document.createElement('button');
    submitBtn2.type = 'submit';
    submitBtn2.className = 'btn btn-primary inline-rating__submit';
    submitBtn2.textContent = 'Отправить оценку';
    const error = document.createElement('p');
    error.className = 'inline-rating__error';

    function applyScore(score) {
      selectedScore = score;
      up.setAttribute('aria-pressed', score === 1 ? 'true' : 'false');
      down.setAttribute('aria-pressed', score === -1 ? 'true' : 'false');
      reasons.hidden = score !== -1;
      commentLabel.hidden = score !== -1;
      updateInlineRatingSubmit(submitBtn2, selectedScore, selectedReason);
    }

    up.addEventListener('click', () => applyScore(1));
    down.addEventListener('click', () => applyScore(-1));
    updateInlineRatingSubmit(submitBtn2, selectedScore, selectedReason);
    ratingForm.addEventListener('submit', async event => {
      event.preventDefault();
      updateInlineRatingSubmit(submitBtn2, selectedScore, selectedReason);
      if (submitBtn2.disabled) return;
      submitBtn2.disabled = true;
      error.textContent = '';
      try {
        const result = await api('/api/rate', {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${activeOrderToken}`,
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({
            score: selectedScore,
            reason: selectedScore === -1 ? selectedReason : null,
            comment: comment.value
          })
        });
        activeCanRate = false;
        ratingSubmitted = true;
        box.innerHTML = '';
        const thanks = document.createElement('p');
        thanks.className = 'inline-rating__thanks';
        thanks.textContent = result.already_rated ? 'Спасибо, оценка уже учтена.' : 'Спасибо, оценка учтена.';
        box.append(thanks);
      } catch (err) {
        error.textContent = err.message || 'Не удалось отправить оценку.';
        updateInlineRatingSubmit(submitBtn2, selectedScore, selectedReason);
      }
    });

    ratingForm.append(titleEl, scoreRow, reasons, commentLabel, submitBtn2, error);
    box.append(ratingForm);
  }

  function renderInlineRatingWidget() {
    const existing = root.querySelector('#inline-rating');
    if (activeStage !== 'delivered' || !activeCanRate || ratingSubmitted || !activeOrderToken) {
      if (existing) existing.remove();
      return;
    }
    if (existing) return;
    const box = document.createElement('div');
    box.id = 'inline-rating';
    box.className = 'inline-rating';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-secondary inline-rating__open';
    button.textContent = 'Оценить результат';
    button.addEventListener('click', () => renderInlineRatingForm(box));
    box.append(button);
    statusBox.append(box);
  }

  const TERMINAL_STAGES = ['delivered', 'failed'];

  async function pollStatus(orderToken) {
    let done = false;
    let attempts = 0;
    // A 429 on the status poll is a pause, not a failure: the order is already made and paid for, and a second press
    // of the button would make a duplicate one. The poll waits Retry-After (else a minute) and goes on; the note in
    // #message replaces the usual text for that time and the old text is put back at the next answer.
    // MAX_RATE_LIMIT_PAUSES such pauses in a row -> the usual error (the button is enabled again).
    let pauses = 0;
    let note = null;
    while (!done) {
      let data;
      try {
        data = await api('/api/status', { headers: { Authorization: `Bearer ${orderToken}` } });
      } catch (err) {
        const pauseMs = TMR.pauseMs(err);
        if (!pauseMs || ++pauses > MAX_RATE_LIMIT_PAUSES) throw err;
        if (!note) note = [message.textContent, message.className];
        setMessage(TMR.isNoAnswer(err) ? TMR.noAnswerMessage({ poll: true }) : TMR.message(err, undefined, { poll: true }), 'bad');
        await new Promise(resolve => setTimeout(resolve, pauseMs));
        continue;
      }
      pauses = 0;
      if (note) { message.textContent = note[0]; message.className = note[1]; note = null; }
      // Read free_quota_remaining BEFORE setStage so renderStatusStructure sees the updated value
      activeFreeRemaining = typeof data.free_quota_remaining === 'number' ? data.free_quota_remaining : null;
      // W5: read queue fields BEFORE setStage so renderStatusStructure sees the fresh values
      activeQueuePosition = typeof data.queue_position === 'number' ? data.queue_position : null;
      activeEtaSeconds = typeof data.eta_seconds === 'number' ? data.eta_seconds : null;
      setStage(data.stage, data.message, data.payment_url, data.can_rate === true, orderToken);
      attempts += 1;
      // awaiting_payment is a user-action state (redirect to the bank): stop polling ONLY once
      // we reach it WITH a valid payment URL — if the URL isn't ready yet, keep polling until
      // it arrives or the cap is hit (per spec §3 round-1/#1/#10).
      const hasValidPayUrl = typeof data.payment_url === 'string' && isValidPaymentUrl(data.payment_url, PAYMENT_ALLOWED_HOSTS);
      done = TERMINAL_STAGES.includes(data.stage)
        || (config.paymentEnabled && data.stage === 'awaiting_payment' && hasValidPayUrl);
      if (!done && attempts >= config.maxPollAttempts) {
        // A large file can legitimately process past the client poll cap; the backend
        // still delivers the result by email, so avoid a scary "contact us" dead-end.
        // The awaiting-payment stall is a real stuck state and keeps the old notice.
        if (data.stage === 'awaiting_payment') {
          setMessage('Превышено время ожидания обработки. Свяжитесь с менеджером.', 'bad');
        } else {
          setMessage('Файл большой — обработка продолжается на сервере. Готовая ведомость придёт на указанную почту, это окно можно закрыть.', 'ok');
        }
        done = true;
      }
      if (!done) await new Promise(resolve => setTimeout(resolve, 5000));
    }
    stopStatusTimer();
  }

  function formatBytes(n) {
    if (n < 1024) return `${n} Б`;
    if (n < 1024 * 1024) return `${Math.round(n / 1024)} КБ`;
    return `${(n / (1024 * 1024)).toFixed(1)} МБ`;
  }

  function renderFileSelection() {
    const file = fileInput.files?.[0];
    if (file) {
      fileNameBox.textContent = `${file.name} · ${formatBytes(file.size)}`;
      uploadZone.classList.add('has-file');
      removeFileBtn.classList.add('is-visible');
    } else {
      fileNameBox.textContent = '';
      uploadZone.classList.remove('has-file');
      removeFileBtn.classList.remove('is-visible');
    }
  }

  fileInput.addEventListener('change', renderFileSelection);
  removeFileBtn.addEventListener('click', event => {
    event.preventDefault();
    try { fileInput.value = ''; fileInput.files = new DataTransfer().files; }
    catch (_) { fileInput.value = ''; }
    fileInput.dispatchEvent(new Event('change', { bubbles: true })); // single render path
  });
  form.addEventListener('reset', () => setTimeout(() => fileInput.dispatchEvent(new Event('change', { bubbles: true })), 0));
  ['dragenter', 'dragover'].forEach(type =>
    uploadZone.addEventListener(type, event => { event.preventDefault(); uploadZone.classList.add('dragover'); })
  );
  ['dragleave', 'dragend'].forEach(type =>
    uploadZone.addEventListener(type, () => uploadZone.classList.remove('dragover'))
  );
  uploadZone.addEventListener('drop', event => {
    event.preventDefault();
    uploadZone.classList.remove('dragover');
    const dropped = event.dataTransfer?.files;
    if (!dropped || !dropped.length) return;
    try {
      const dt = new DataTransfer();
      for (const f of dropped) dt.items.add(f);
      fileInput.files = dt.files;
    } catch (_) {
      try { fileInput.files = dropped; } catch (_) { /* browser refused programmatic set */ }
    }
    fileInput.dispatchEvent(new Event('change', { bubbles: true }));
  });

  // The order that was made but not finished: its upload, or its first status check, met the 429 (or got no answer).
  // The next press of the button with the same form content goes on with THIS order — the file is uploaded to it,
  // its status is asked for it again — so a second order is not made and the first one is not left without its file.
  // Other form content, or another kind of error, starts a new order as before.
  let pending = null; // { fp, order, uploaded }
  const isThrottle = err => TMR.isRateLimit(err, err.data) || TMR.isNoAnswer(err);
  // the text for a stored order whose status the 429 (or a lost answer) stopped reading for good: the page resumes
  // such an order by its token after a reload
  function stalledText(err, fallback) {
    if (TMR.isRateLimit(err, err.data)) return TMR.message(err, err.data, { again: 'обновите страницу' });
    if (TMR.isNoAnswer(err)) return TMR.noAnswerMessage({ again: 'обновите страницу' });
    return err.message || fallback;
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();
    // Disable submit for the entire submit+poll cycle — re-enabled in finally after pollStatus completes.
    // This prevents a second concurrent order while polling is active (no generation-counter needed).
    submitBtn.disabled = true;
    statusBox.innerHTML = '';
    let fileSent = false; // the order is made and its file is on the server
    try {
      if (!consentInput.checked) throw new Error(config.consentError);
      if (!emailInput.validity.valid) throw new Error('Укажите корректный email.');
      const file = fileInput.files?.[0];
      if (fileInput.files?.length !== 1) throw new Error('Нужен ровно один файл.');
      await validateFile(file);
      const orderBody = {
        consent_version: config.consentVersion,
        optin_extended_retention: optinInput ? optinInput.checked : false,
        email: emailInput.value.trim(),
        website: websiteInput ? websiteInput.value || '' : ''
      };
      // product field is omitted entirely when null (backend uses its own default)
      if (config.product !== null) orderBody.product = config.product;
      const fp = JSON.stringify([config.product, orderBody.email, orderBody.optin_extended_retention,
        file.name, file.size, file.lastModified]);
      // this form content already has an order that was not finished: go on with it
      const unfinished = pending && pending.fp === fp ? pending : null;
      pending = null;
      let order = unfinished ? unfinished.order : null;
      if (!order) {
        setMessage('Создаём заказ...');
        const idemKey = idemKeyFor(fp);
        try {
          order = await api('/api/orders', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'Idempotency-Key': idemKey },
            body: JSON.stringify(orderBody)
          });
          idemSettled();
        } catch (err) {
          idemSettled(err);
          throw err;
        }
      }
      if (!order.order_id || !order.order_token || !order.upload_token) {
        setMessage('Заявка принята.', 'ok');
        return;
      }
      if (!unfinished || !unfinished.uploaded) {
        const fd = new FormData();
        fd.append('file', file, file.name);
        setMessage(config.uploadMessage(order.payment_required === true));
        try {
          await api('/api/upload', {
            method: 'POST',
            headers: { Authorization: `Bearer ${order.upload_token}` },
            body: fd
          });
        } catch (err) {
          // the file did not reach the made order: the next press uploads it to the same order
          pending = { fp, order, uploaded: false };
          throw err;
        }
      }
      fileSent = true;
      startProcessing('Файл принят. Проверяем статус заказа.');
      try {
        await pollStatus(order.order_token);
      } catch (err) {
        // the status of the made order could not be read: the next press asks for it again, a new order is not made
        pending = { fp, order, uploaded: true };
        throw err;
      }
    } catch (err) {
      stopStatusTimer();
      // «Заказ принят.» — the file is on the server, only its status could not be checked
      setMessage((fileSent && pending ? 'Заказ принят. ' : '') + (err.message || 'Не удалось отправить заказ.'), err.verbatim ? 'bad' : 'bad');
    } finally {
      // Re-enable submit ONLY after pollStatus completes — button stays disabled for the entire poll cycle
      submitBtn.disabled = false;
    }
  });

  const sourceTabs = [...root.querySelectorAll('.source-tab')];
  const previewLabel = root.querySelector('.result-preview__head .mono');

  function activateSourceTab(activeIndex) {
    sourceTabs.forEach((tab, i) => {
      const isActive = i === activeIndex;
      tab.classList.toggle('active', isActive);
      tab.setAttribute('aria-pressed', isActive ? 'true' : 'false');
    });
    if (previewLabel && config.sourceViewLabels[activeIndex]) {
      previewLabel.textContent = config.sourceViewLabels[activeIndex];
    }
  }

  sourceTabs.forEach((tab, index) => {
    tab.addEventListener('click', () => activateSourceTab(index));
  });

  let resuming = false;
  async function resume(orderToken) {
    if (!orderToken || resuming || submitBtn.disabled) return false;
    resuming = true;
    submitBtn.disabled = true;
    try {
      startProcessing('Восстанавливаем статус заказа.');
      await pollStatus(orderToken);
    } catch (err) {
      stopStatusTimer();
      setMessage(stalledText(err, 'Не удалось получить статус заказа.'), 'bad');
    } finally {
      submitBtn.disabled = false;
      resuming = false;
    }
    return true;
  }

  return { resume };
}
