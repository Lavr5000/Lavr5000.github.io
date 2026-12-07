/* AI Vibes — кнопки тарифов: окно оплаты (AI_PAY.enabled) или окно заявки сообщением.
 * Без скриптов кнопка остаётся ссылкой на блок контактов. */
(function () {
  'use strict';
  var cfg = window.AI_PAY || { enabled: false };
  var $ = function (id) { return document.getElementById(id); };
  var MAIL = 'lavr5000xxx@gmail.com';
  /* the same alphabet the server accepts for the contact (POST /api/orders, after trimming spaces) */
  var CONTACT_RE = /^[A-Za-zА-Яа-яЁё0-9 +\-()@._]{3,80}$/;
  var CONTACT_BAD_TEXT = 'В телефоне или нике допустимы только буквы, цифры, пробел и знаки + - ( ) @ . _ — без запятых и других символов.';
  var CONTACT_EMPTY_TEXT = 'Укажите телефон или ник в мессенджере — по нему с вами свяжутся.';
  var FAIL_TEXT = 'Не получилось создать оплату. Напишите нам в MAX, Telegram или на почту — оформим заказ вручную.';
  /* the shared text of the 429 answer (nginx limit_req, the app's rate_limited): assets/too-many-requests.js, loaded before this file */
  var TMR = window.AIVibesTooManyRequests;
  /* 429 is not a broken payment but a request to wait: its own text instead of «write to us».
     The request is never repeated by the script — only by the user's press. */
  var failText = function (e) {
    var res = e && e.res;
    if (res && TMR && TMR.isRateLimit(res, res.body)) return TMR.message(res, res.body);
    /* no answer at all (no network, timeout, or a 429 that nginx made without CORS headers — the browser does not let
       the page read it): wait and press again; «write to us» stays as the way around */
    if (TMR && TMR.isNoAnswer(e)) return TMR.noAnswerMessage({ manual: true });
    return FAIL_TEXT;
  };
  /* test link: /?product=<id>&tp=<token> (the link of the bot and of the owner's checks). The token is read once and kept in memory only;
   * it opens the order dialog of ITS product even when the product is closed for payment (held), and goes to the backend as `tp`.
   * An invalid token is an explicit error, never a silent fall back to the catalog price. */
  var query = new URLSearchParams(window.location.search);
  var linkProduct = (query.get('product') || '').replace(/[^a-z0-9-]/g, '').slice(0, 40);
  var testToken = (query.get('tp') || '').replace(/[^A-Za-z0-9._~-]/g, '').slice(0, 200);
  if (testToken || query.has('tp')) {
    try {
      query.delete('tp');
      var rest = query.toString();
      window.history.replaceState(null, '', window.location.pathname + (rest ? '?' + rest : '') + window.location.hash);
    } catch (e) { /* the address bar is optional */ }
  }
  var buttons = Array.prototype.slice.call(document.querySelectorAll('a[data-pay]'));
  var requests = Array.prototype.slice.call(document.querySelectorAll('a[data-request]'));
  if (!buttons.length && !requests.length) return;

  var storeKey = function (id) { return 'av-pay:' + id; };
  /* the saved idempotency key of a test order is separate from the one of an ordinary order of the same product */
  var slot = function (b) { return b.dataset.serviceId + (isTest(b) ? ':test' : ''); };
  var load = function (id) {
    try { return JSON.parse(sessionStorage.getItem(storeKey(id)) || 'null'); } catch (e) { return null; }
  };
  var save = function (id, v) {
    try { sessionStorage.setItem(storeKey(id), JSON.stringify(v)); } catch (e) { /* storage is optional */ }
  };
  var uuid = function () {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    var b = new Uint8Array(16); crypto.getRandomValues(b);
    b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
    var h = Array.prototype.map.call(b, function (x) { return ('0' + x.toString(16)).slice(-2); }).join('');
    return h.slice(0, 8) + '-' + h.slice(8, 12) + '-' + h.slice(12, 16) + '-' + h.slice(16, 20) + '-' + h.slice(20);
  };

  /* Услуги, по которым эта версия сайта НЕ создаёт платёж ни при каких настройках (запрет в коде, не в конфиге).
   * VIP 45 000 ₽: оплата откроется отдельным решением — тогда id убирают отсюда и из heldServices. */
  var NEVER_PAY = ['setup-vip'];
  var SAFE_LINK = /^https:\/\/max\.ru\/[A-Za-z0-9_.\/?=&%-]+$/;
  var inList = function (list, id) { return (list || []).indexOf(id) !== -1; };
  /* оплата включена для кнопки, если включена в целом, услуга не придержана (cfg.heldServices) и не запрещена */
  var payOn = function (b) {
    var id = b.dataset.serviceId;
    return !!cfg.enabled && !inList(cfg.heldServices, id) && !inList(NEVER_PAY, id);
  };
  /* the test link opens the dialog of its own product, held or not; the never-pay ban stays */
  var testOn = function (b) {
    var id = b.dataset.serviceId;
    return !!cfg.enabled && !!testToken && id === linkProduct && !inList(NEVER_PAY, id);
  };
  var dialogOn = function (b) { return payOn(b) || testOn(b); };
  var isTest = function (b) { return !!b && testOn(b); };
  var consentVersionOf = function (id) {
    return (cfg.consentVersions && cfg.consentVersions[id]) || cfg.consentVersion;
  };
  /* отдельная галочка ПДн: обязательна, когда её блок показан для текущей услуги ([data-consent-for] без hidden) */
  /* the consent texts of a product may be those of another one: cfg.consentAlias {"setup-max-agent": "setup-start"} */
  var textId = function (id) { return (cfg.consentAlias && cfg.consentAlias[id]) || id; };
  var mine = function (el, id) { return el.getAttribute('data-consent-for') === textId(id); };
  var boxOk = function (inputId) {
    var inp = $(inputId);
    var box = inp && inp.closest ? inp.closest('[data-consent-for]') : null;
    if (!inp || !box || !current || !mine(box, current.dataset.serviceId)) return true;
    return !!inp.checked;
  };
  var pdOk = function () { return boxOk('pay-consent-pd'); };
  /* the separate tick for remote access to the computer (soglasie-dostup.html) */
  var rdOk = function () { return boxOk('pay-consent-rd'); };

  buttons.forEach(function (b) {
    /* a button with data-signup keeps its own label «Записаться» */
    if (!payOn(b) && !b.hasAttribute('data-signup')) b.textContent = 'Заказать за ' + b.dataset.priceLabel;
  });

  /* ---------- окно заявки сообщением ---------- */
  var orderDlg = $('order-dialog');
  var openOrder = function (b) {
    if (!orderDlg || !orderDlg.showModal) return false;
    $('order-service').textContent = b.dataset.order;
    $('order-price').textContent = b.dataset.priceLabel;
    var verb = b.hasAttribute('data-signup') ? 'записаться на' : 'заказать';
    $('order-mail').href = 'mailto:' + MAIL + '?subject=' + encodeURIComponent('Заявка: ' + b.dataset.order) +
      '&body=' + encodeURIComponent('Здравствуйте! Хочу ' + verb + ': ' + b.dataset.order + ' (' + b.dataset.priceLabel + ').');
    orderDlg.showModal();
    return true;
  };

  /* ---------- окно оплаты ---------- */
  var payDlg = $('pay-dialog'), form = $('pay-form'), status = $('pay-status'), submit = $('pay-submit');
  var current = null, openedAt = 0, busy = false;
  var setStatus = function (state, text) { status.dataset.state = state; status.textContent = text || ''; };
  var setBusy = function (on) { busy = on; submit.disabled = on; };

  /* kopecks -> «100 ₽» */
  var rub = function (kop) {
    var n = Number(kop);
    return (n / 100).toLocaleString('ru-RU', { maximumFractionDigits: 2 }).replace(/[\u00a0\u202f]/g, ' ') + ' ₽';
  };
  var panel = function (name) {
    var f = $('pay-form'), d = $('pay-done');
    if (f) f.hidden = name !== 'form';
    if (d) d.hidden = name !== 'done';
  };

  var openPay = function (b, fresh) {
    if (!payDlg || !payDlg.showModal || !form) return false;
    current = b;
    panel('form');
    $('pay-service').textContent = b.dataset.order;
    if (isTest(b)) {
      /* the sum of a test order comes from the backend answer, not from the markup */
      $('pay-price').textContent = 'по тестовой ссылке';
      submit.textContent = 'Оформить заказ';
    } else {
      $('pay-price').textContent = b.dataset.priceLabel;
      submit.textContent = 'Перейти к оплате ' + b.dataset.priceLabel;
    }
    /* у услуги может быть свой текст согласия и своя версия: [data-consent-for="<id>"] + cfg.consentVersions */
    var own = null;
    Array.prototype.forEach.call(document.querySelectorAll('[data-consent-for]'), function (el) {
      var is = mine(el, b.dataset.serviceId);
      el.hidden = !is;
      if (is) own = el;
    });
    var t1 = $('pay-consent-text');
    if (t1) t1.hidden = !!own;
/* у набора для риэлторов свой текст согласия и своя версия */
    var rl = b.dataset.consent === 'rieltor';
    var t2 = $('pay-consent-text-rieltor');
    if (rl && t2) t2.hidden = false; /* показан и общим переключателем [data-consent-for] */
    var saved = load(slot(b));
    if (saved) {
      if (saved.email && !$('pay-email').value) $('pay-email').value = saved.email;
      if (saved.contact && !$('pay-contact').value) $('pay-contact').value = saved.contact;
      if (fresh) { saved.key = ''; save(slot(b), saved); }
    }
    setStatus('idle', ''); setBusy(false);
    openedAt = Date.now();
    payDlg.showModal();
    return true;
  };

  var hostAllowed = function (url) {
    try {
      var u = new URL(url);
      return u.protocol === 'https:' && (cfg.allowedPayHosts || []).indexOf(u.hostname) !== -1;
    } catch (e) { return false; }
  };

  var request = function (payload, key) {
    var ctl = new AbortController();
    var timer = setTimeout(function () { ctl.abort(); }, cfg.timeoutMs || 15000);
    return fetch(cfg.api + '/api/orders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key },
      body: JSON.stringify(payload),
      signal: ctl.signal
    }).then(function (r) {
      clearTimeout(timer);
      return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, body: j, headers: r.headers }; });
    }, function () {
      /* the request got no answer (no network, timeout, or a 429 that the browser could not read): its own error */
      clearTimeout(timer);
      throw TMR && TMR.noAnswer ? TMR.noAnswer() : new Error(FAIL_TEXT);
    });
  };

  /* screen «Заказ оформлен» (no payment): the link to the bot and the code as on the page «Спасибо» */
  var showDone = function (b) {
    panel('done');
    var link = $('done-link'), code = $('done-code'), wrap = $('done-code-wrap');
    var url = typeof b.bot_link === 'string' ? b.bot_link : b.link;   /* bot_link: the answer of the backend; link: the field of the handoff page */
    var ok = typeof url === 'string' && SAFE_LINK.test(url);
    if (link) { link.hidden = !ok; if (ok) link.href = url; }
    /* the max.ru link opens the MAX app; for a PC without it: the same path on the web version */
    var web = $('done-web'), webWrap = $('done-web-wrap');
    var webOk = ok && url.indexOf('https://max.ru/') === 0;
    if (web && webOk) web.href = 'https://web.max.ru/' + url.slice('https://max.ru/'.length);
    if (webWrap) webWrap.hidden = !webOk;
    var hasCode = typeof b.code === 'string' && /^[A-Z2-9 -]{12,20}$/.test(b.code);
    if (wrap) wrap.hidden = !hasCode;
    if (code) code.textContent = hasCode ? b.code : '';
    var num = $('done-number');
    if (num) num.textContent = typeof b.order_number === 'string' && /^AV-[0-9A-F]{8}$/.test(b.order_number) ? b.order_number : '';
    var dlgClose = $('done-close');
    if (dlgClose) dlgClose.focus();
  };

  var send = function (retried) {
    var id = current.dataset.serviceId;
    /* ещё одна страховка к payOn: запрещённая или придержанная услуга заказ не создаёт (кроме своей тестовой ссылки) */
    if (!dialogOn(current)) return Promise.reject(new Error('service is not open for payment'));
    /* услуге с отдельной версией согласия нужен и отдельный текст на странице */
    if (consentVersionOf(id) !== cfg.consentVersion && !document.querySelector('[data-consent-for="' + textId(id) + '"]')) return Promise.reject(new Error('consent text missing'));
    if (!pdOk()) return Promise.reject(new Error('personal data consent missing'));
    if (!rdOk()) return Promise.reject(new Error('remote access consent missing'));
    var email = $('pay-email').value.trim(), contact = $('pay-contact').value.trim();
    var test = isTest(current);
    var sl = slot(current);
    var saved = load(sl) || {};
    var same = saved.email === email && saved.contact === contact && saved.key;
    var key = same ? saved.key : uuid();
    save(sl, { key: key, email: email, contact: contact, ts: Date.now() });
    var payload = { product: id, email: email, contact: contact, consent_version: current.dataset.consentVersion || consentVersionOf(id), website: $('pay-site').value };
    /* the backend reads the test token from the field `tp` (webintake/app.py) */
    if (test) { payload.tp = testToken; }
    return request(payload, key).then(function (res) {
      /* устаревшая ссылка — новый заказ; уже оплаченный заказ (order_already_paid) повторять нельзя */
      if (res.status === 409 && (res.body || {}).error_code === 'payment_link_expired' && !retried) {
        save(sl, { key: '', email: email, contact: contact, ts: Date.now() });
        return send(true);
      }
      var b = res.body || {};
      /* test link: a refused token is an explicit error, the catalog price is never substituted */
      if (test && res.status >= 400 && res.status < 500 && (b.error_code === 'bad_test_token' || res.status === 403 || res.status === 422)) {
        var bad = new Error('bad_test_token');
        bad.badToken = true;
        throw bad;
      }
      /* the server refused the contact: say what is wrong with it, not «could not create the payment» */
      if (res.status === 400 && (b.error_code === 'invalid_contact' || b.error_code === 'contact_required')) {
        var badContact = new Error(b.error_code);
        badContact.userMessage = b.error_code === 'contact_required' ? CONTACT_EMPTY_TEXT : CONTACT_BAD_TEXT;
        badContact.focusId = 'pay-contact';
        throw badContact;
      }
      /* an order without payment (the «comp» token): the order screen with the same bot link as after a payment */
      if (test && res.status === 200 && !b.payment_url && (b.payment_required === false || b.comp === true || Number(b.amount) === 0)) {
        showDone(b);
        return;
      }
      if (res.status !== 200 || !b.payment_url) {
        /* the answer stays with the error: failText() recognises the 429 by it */
        var miss = new Error('order ' + res.status);
        miss.res = res;
        throw miss;
      }
      if (test) {
        /* the sum comes from the answer: a whole number of kopecks, positive, not above the catalog price */
        var kop = Number(b.amount);
        if (!(kop > 0 && Math.floor(kop) === kop && kop <= Number(current.dataset.amount))) throw new Error('amount mismatch');
        $('pay-price').textContent = rub(kop);
      } else if (String(b.amount) !== String(current.dataset.amount)) throw new Error('amount mismatch');
      if (!hostAllowed(b.payment_url)) throw new Error('host not allowed');
      setStatus('redirect', 'Открываем страницу оплаты Т-Банка…');
      window.location.assign(b.payment_url);
    });
  };

  if (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (busy || !current) return;
      var email = $('pay-email').value.trim(), contact = $('pay-contact').value.trim();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) { setStatus('error', 'Укажите почту — на неё придёт кассовый чек.'); $('pay-email').focus(); return; }
      if (contact.length < 3) { setStatus('error', CONTACT_EMPTY_TEXT); $('pay-contact').focus(); return; }
      if (!CONTACT_RE.test(contact)) { setStatus('error', CONTACT_BAD_TEXT); $('pay-contact').focus(); return; }
      if (!$('pay-consent').checked) { setStatus('error', 'Отметьте согласие с офертой и политикой.'); $('pay-consent').focus(); return; }
      /* у услуги может быть отдельная обязательная галочка согласия на обработку персональных данных (152-ФЗ: отдельно от оферты) */
      if (!pdOk()) { setStatus('error', 'Отметьте согласие на обработку персональных данных.'); $('pay-consent-pd').focus(); return; }
      if (!rdOk()) { setStatus('error', 'Отметьте согласие на удалённый доступ к компьютеру.'); $('pay-consent-rd').focus(); return; }
      /* ловушка: заполнена сразу после открытия — тихий отказ; автозаполнение позже её не трогает */
      if ($('pay-site').value && Date.now() - openedAt < 2000) { setStatus('error', FAIL_TEXT); return; }
      setBusy(true); setStatus('busy', 'Создаём заказ…');
      send(false).then(function () {
        /* an order without payment ends on the order screen: the form can be used again */
        if ($('pay-done') && !$('pay-done').hidden) { setBusy(false); setStatus('idle', ''); }
      }).catch(function (e) {
        setBusy(false);
        if (e && e.userMessage) { setStatus('error', e.userMessage); if (e.focusId && $(e.focusId)) $(e.focusId).focus(); return; }
        setStatus('error', e && e.badToken ? 'Тестовая ссылка недействительна: она уже использована, просрочена или выдана на другой продукт. Запросите новую.' : failText(e));
      });
    });
  }

  /* услуги, которые всегда заказывают сообщением */
  requests.forEach(function (b) {
    b.addEventListener('click', function (e) { if (openOrder(b)) e.preventDefault(); });
  });

  buttons.forEach(function (b) {
    b.addEventListener('click', function (e) {
      var opened = dialogOn(b) ? openPay(b, false) : openOrder(b);
      if (opened) e.preventDefault();
    });
  });

  /* deep link /?product=<id>: the dialog of that product opens at once (links from the bot); a closed product shows its request dialog */
  var deepLink = function () {
    if (!linkProduct) return;
    var btn = document.querySelector('#tarify a[data-pay][data-service-id="' + linkProduct + '"]') ||
      document.querySelector('a[data-pay][data-service-id="' + linkProduct + '"]');
    if (!btn) return;
    if (dialogOn(btn)) openPay(btn, false); else openOrder(btn);
  };
  var doneClose = $('done-close');
  if (doneClose) doneClose.addEventListener('click', function () { if (payDlg && payDlg.close) payDlg.close(); });

  /* возврат кнопкой «назад» со страницы банка: снять блокировку */
  window.addEventListener('pageshow', function () { if (form) { setBusy(false); setStatus('idle', ''); } });

  /* повтор после отказа: /#tarify?… нельзя, поэтому метка в sessionStorage со страницы «Спасибо» */
  try {
    var retry = sessionStorage.getItem('av-pay:retry');
    if (retry && cfg.enabled) {
      sessionStorage.removeItem('av-pay:retry');
      var btn = document.querySelector('#tarify a[data-pay][data-service-id="' + retry.replace(/[^a-z-]/g, '') + '"]');
      if (btn && payOn(btn)) openPay(btn, true);
    }
  } catch (e) { /* storage is optional */ }
  deepLink();
})();
