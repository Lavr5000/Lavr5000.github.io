/* AI Vibes — страница «Спасибо»: номер заказа из адреса показывается только как текст и только по шаблону.
 * Товары с выдачей через бота (сейчас «Старт»; механизм общий для любого товара выдачи): банк возвращает плательщика
 * с параметром r (его знает только тот, кто платил); по паре «номер + r» сайт отдаёт ссылку на бота и код
 * (GET /api/rieltor/handoff -> product, status, link, code, bot_name). Всё выводится как текст; ссылка — только на max.ru.
 * Тексты зависят от товара (TEXTS); неизвестный товар получает общие.
 * Разовые услуги (usl-): тот же параметр r (hex), статус заказа — GET /api/uslugi-site/handoff. */
(function () {
  'use strict';
  var API = 'https://api.ai-vibes.ru';
  /* the shared text of the 429 answer: /assets/too-many-requests.js, loaded before this file;
   * the page also works without it — then a 429 ends the poll as before */
  var TMR = window.AIVibesTooManyRequests;
  var MAX_RATE_LIMIT_PAUSES = 5;
  var q = new URLSearchParams(window.location.search);
  var n = q.get('n') || '';
  var valid = /^AV-[0-9A-F]{8}$/.test(n);
  var isUslugi = /^usl-[0-9a-f]{8}$/.test(n);
  var KEY_RE = isUslugi ? /^[0-9a-f]{20}$/ : /^[A-Z2-9]{20}$/;
  var SECTIONS = ['spasibo-plain', 'spasibo-ok', 'spasibo-fail', 'spasibo-rieltor', 'spasibo-handoff'];
  var $ = function (id) { return document.getElementById(id); };
  var show = function (id) {
    SECTIONS.forEach(function (x) {
      var el = $(x); if (el) el.hidden = x !== id;
    });
  };

  /* параметр r: берём из адреса, прячем из строки браузера, на случай обновления страницы держим в сессии */
  var readReturnKey = function () {
    var r = q.get('r') || '';
    try {
      if (r && KEY_RE.test(r)) {
        sessionStorage.setItem('av-rl:' + n, r);
        if (window.history && history.replaceState) history.replaceState(null, '', window.location.pathname + '?n=' + encodeURIComponent(n));
      } else if (!r) {
        r = sessionStorage.getItem('av-rl:' + n) || '';
      }
    } catch (e) { /* storage is optional */ }
    return KEY_RE.test(r) ? r : '';
  };

  var setText = function (id, text) { var el = $(id); if (el) el.textContent = text; };
  var setHidden = function (id, hidden) { var el = $(id); if (el) el.hidden = hidden; };
  /* the https://max.ru/<bot>?start=<token> link opens the MAX app; on a PC without it the landing does nothing,
   * so a second link leads to the web version (same path, host web.max.ru); '' when the link is not a max.ru one */
  var webLink = function (link) { return typeof link === 'string' && link.indexOf('https://max.ru/') === 0 ? 'https://web.max.ru/' + link.slice('https://max.ru/'.length) : ''; };
  var setWebLink = function (p, link) {
    var el = $(p + '-web'), href = webLink(link);
    if (el && href) el.href = href;
    setHidden(p + '-web-wrap', !href);
  };
  var SAFE_LINK = /^https:\/\/max\.ru\/[A-Za-z0-9_.\/?=&%-]+$/;

  /* тексты по товару; ключи — id услуги, как их отдаёт бэкенд (в поле product допускается и короткое имя) */
  var TEXTS = {
    'setup-start': {
      title: 'Оплата получена',
      lead: 'Нажмите кнопку ниже — откроется наш бот в MAX. Нажмите в нём «Начать»: бот сам проведёт вас по настройке «Старта» — согласие, анкета, проверка компьютера, установка.',
      fallback: function (bot) { return 'Если ссылка не открылась: найдите в MAX бот «' + bot + '», нажмите «Начать» и отправьте ему этот код:'; },
      note: 'Эти же ссылка и код придут на почту, которую вы указали при оплате, — письмо продублирует их. Код действует 14 дней и подходит для одного чата.',
      bound: function (bot) { return 'Продолжайте настройку в чате с ботом «' + bot + '» в MAX: он ведёт вас по шагам.'; }
    }
  };
  var GENERIC = {
    title: 'Оплата получена',
    lead: 'Откройте нашего бота в MAX и нажмите «Начать» — он проведёт вас по настройке.',
    fallback: function (bot) { return 'Если ссылка не открыла бота: найдите в MAX бот «' + bot + '», нажмите «Начать» и отправьте ему этот код:'; },
    note: 'Эти же ссылка и код придут на указанную вами почту. Код действует 14 дней и подходит для одного чата.',
    bound: function (bot) { return 'Продолжайте настройку в чате с ботом «' + bot + '» в MAX.'; }
  };
  var textsFor = function (product) {
    var id = typeof product === 'string' ? product.slice(0, 40) : '';
    if (id === 'start') id = 'setup-start';
    return Object.prototype.hasOwnProperty.call(TEXTS, id) ? TEXTS[id] : GENERIC;
  };

  /* ответ сайта -> экран; возвращает true, если дальше опрашивать не нужно */
  var render = function (j) {
    if (!j || typeof j.status !== 'string') return true;
    var botName = typeof j.bot_name === 'string' ? j.bot_name.slice(0, 80) : 'Помощник: подключение';
    var T = textsFor(j.product);
    setText('ho-number', n);
    setHidden('ho-link-wrap', true); setHidden('ho-web-wrap', true); setHidden('ho-code-wrap', true); setText('ho-note', '');
    if (j.status === 'ready' && typeof j.link === 'string' && SAFE_LINK.test(j.link) && typeof j.code === 'string' && /^[A-Z2-9 -]{12,20}$/.test(j.code)) {
      show('spasibo-handoff');
      setText('ho-title', T.title);
      setText('ho-lead', T.lead);
      $('ho-link').href = j.link;
      setWebLink('ho', j.link);
      setHidden('ho-link-wrap', false);
      setText('ho-fallback', T.fallback(botName));
      setText('ho-code', j.code);
      setHidden('ho-code-wrap', false);
      setText('ho-note', T.note);
      return true;
    }
    if (j.status === 'bound') {
      show('spasibo-handoff');
      setText('ho-title', 'Бот уже подключён');
      setText('ho-lead', T.bound(botName));
      return true;
    }
    if (j.status === 'check_mail') {
      show('spasibo-handoff');
      setText('ho-title', 'Оплата получена');
      setText('ho-lead', 'Ссылка на бота и код отправлены на указанную вами почту. Письма нет? Проверьте папку «Спам» или напишите нам и назовите номер заказа.');
      return true;
    }
    if (j.status === 'expired') {
      show('spasibo-handoff');
      setText('ho-title', 'Срок кода истёк');
      setText('ho-lead', 'Напишите нам и назовите номер заказа — выдадим новый.');
      return true;
    }
    if (j.status === 'refunded') {
      show('spasibo-handoff');
      setText('ho-title', 'Оплата возвращена');
      setText('ho-lead', 'По этому заказу деньги возвращены, подключение закрыто. Вопросы — напишите нам.');
      return true;
    }
    return false; /* pending: банк ещё подтверждает */
  };

  /* A 429 («слишком много запросов подряд») in a handoff poll, or an answer that did not come at all (no network, or a
   * 429 that nginx made without CORS headers — the browser does not let the page read it), is a pause, not a failure:
   * the block is shown with its title and the note. Returns how long to wait (ms); -1 when the wait is too long for
   * this page; 0 when the answer is neither. The poll only repeats a read (GET), it never makes an order.
   * `a` is {res, j} (the answer and its parsed body) or the «no answer» error of the module;
   * `p` is the id prefix of the block: ho- or rl- */
  var throttled = function (a, block, p, title) {
    if (!TMR) return 0;
    var limited = TMR.isRateLimit(a.res, a.j);
    if (!limited && !TMR.isNoAnswer(a)) return 0;
    var seconds = limited ? (TMR.retryAfterSeconds(a.res, a.j) || TMR.DEFAULT_SECONDS) : TMR.DEFAULT_SECONDS;   /* no Retry-After: a minute */
    show(block);
    setText(p + '-number', n);
    setText(p + '-title', title);
    setText(p + '-lead', limited ? TMR.message(a.res, a.j, { poll: true }) : TMR.noAnswerMessage({ poll: true }));
    return seconds > TMR.MAX_PAUSE_SECONDS ? -1 : seconds * 1000;
  };
  /* the 429 (or the silence) outlasts the pauses, or the wait is too long: the page asks no more — the text says
   * to reload it; the poll starts again after that */
  var stillThrottled = function (a, p) {
    setText(p + '-lead', TMR.isRateLimit(a.res, a.j)
      ? TMR.message(a.res, a.j, { again: 'обновите страницу' })
      : TMR.noAnswerMessage({ again: 'обновите страницу' }));
  };

  /* the poll itself: one read every 5 s, up to 24 times; draw(j) returns true when there is nothing to wait for */
  var watchHandoff = function (url, block, p, title, draw) {
    var tries = 0, pauses = 0;
    var poll = function () {
      fetch(url, { cache: 'no-store' }).then(function (res) {
        /* the body is read patiently: the 429 page of nginx is HTML, and the answer itself is what matters */
        return res.json().catch(function () { return null; }).then(function (j) { return { res: res, j: j }; });
      }, function (e) {
        /* no answer at all: the error of the module (its own pause and text); without the module the poll ends as before */
        if (!TMR) throw e;
        return TMR.noAnswer();
      }).then(function (a) {
        var wait = throttled(a, block, p, title);
        if (wait) {
          if (wait < 0) { stillThrottled(a, p); return; }   /* too long to wait on this page */
          if (pauses < MAX_RATE_LIMIT_PAUSES) { pauses += 1; setTimeout(poll, wait); return; }
          stillThrottled(a, p);
          return;
        }
        pauses = 0;
        if (draw(a.j)) return;
        if (++tries < 24) setTimeout(poll, 5000);
      }).catch(function () { /* без связи остаётся обычный текст страницы; письмо придёт отдельно */ });
    };
    poll();
  };

  var startHandoff = function (r) {
    watchHandoff(API + '/api/rieltor/handoff?n=' + encodeURIComponent(n) + '&r=' + encodeURIComponent(r),
      'spasibo-handoff', 'ho', 'Оплата получена, ссылка на бота готовится', render);
  };

  /* разовая услуга (usl-): банк вернул с номером заказа и r; подтверждение — опрос статуса заказа */
  var USL_CODE = /^[ABCDEFGHJKMNPQRSTUVWXYZ2-9]{4}-[ABCDEFGHJKMNPQRSTUVWXYZ2-9]{4}$/;   /* код услуги: 8 знаков без I L O 0 1 */
  var renderUslugi = function (j) {
    setText('rl-number', n);
    setHidden('rl-link-wrap', true); setHidden('rl-web-wrap', true); setHidden('rl-code-wrap', true); setText('rl-note', ''); setText('rl-code', '');
    show('spasibo-rieltor');
    if (j && j.status === 'paid' && typeof j.link === 'string' && SAFE_LINK.test(j.link)) {
      setText('rl-title', 'Оплата получена');
      setText('rl-lead', 'Откройте бота в MAX по кнопке — заказ уже привязан к этому чату, продолжите там: бот задаст вопросы по услуге и пришлёт готовый документ.');
      $('rl-link').href = j.link;
      setWebLink('rl', j.link);
      setHidden('rl-link-wrap', false);
      setText('rl-fallback', 'Ссылка не открылась? Напишите нам и назовите номер заказа выше — отправим новую.');
      setText('rl-note', 'Ссылка одноразовая: открывается один раз и привязывает заказ к первому чату.');
      /* ДКП п. 1 (03.12): запасной код, если сервер его отдал; старый сервер поля code не шлёт — блока нет */
      if (typeof j.code === 'string' && USL_CODE.test(j.code)) {
        setText('rl-fallback', 'Если ссылка не открылась: откройте бота в MAX, нажмите «Я оплатил на сайте» и введите код');
        setText('rl-code', j.code);
        setHidden('rl-code-wrap', false);
      }
      return true;
    }
    if (j && (j.status === 'expired' || j.status === 'problem')) {
      setText('rl-title', j.status === 'expired' ? 'Срок оплаты истёк' : 'Заказ требует внимания');
      setText('rl-lead', 'Напишите нам и назовите номер заказа выше — разберёмся и поможем.');
      return true;
    }
    setText('rl-title', 'Оплата обрабатывается');
    setText('rl-lead', 'Банк подтверждает платёж; это занимает до пары минут. Не закрывайте страницу — как только подтвердится, здесь появится кнопка для перехода в чат с ботом.');
    return false; /* pending: продолжаем опрос */
  };

  var startUslugi = function (r) {
    watchHandoff(API + '/api/uslugi-site/handoff?n=' + encodeURIComponent(n) + '&r=' + encodeURIComponent(r),
      'spasibo-rieltor', 'rl', 'Оплата обрабатывается', renderUslugi);
  };
  if (q.get('fail') === '1') {
    show('spasibo-fail');
    var retry = $('retry-pay');
    if (retry && isUslugi) retry.href = '/rieltor/#uslugi';
    else if (retry) retry.addEventListener('click', function () {
      try {
        var id = ['setup-start', 'setup-vip', 'setup-rieltor'].filter(function (s) { return sessionStorage.getItem('av-pay:' + s); })[0];
        if (id) sessionStorage.setItem('av-pay:retry', id);
      } catch (e) { /* storage is optional */ }
    });
  } else if (valid || isUslugi) {
    $('order-number').textContent = n;
    show('spasibo-ok');
    var r = readReturnKey();
    if (r && isUslugi) startUslugi(r);
    else if (r) startHandoff(r);
  }
})();
