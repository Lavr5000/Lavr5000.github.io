/* Демонстрации агентов на главной: «Старт», «Агент в MAX», VIP. Один общий проигрыватель кадров, без внешних запросов.
 * Кнопка [data-demo="start|max|vip"] открывает окно: кадр, подпись, шаги, пауза, назад/вперёд; Esc и кнопка закрывают.
 * Текст на экранах телефона и ноутбука нарисован в самих кадрах (вымышленные данные); подписи шагов — здесь.
 * Автопроигрывание выключено при prefers-reduced-motion. */
(function () {
  'use strict';
  var triggers = Array.prototype.slice.call(document.querySelectorAll('[data-demo]'));
  if (!triggers.length) return;

  var FRAMES = [1, 2, 3, 4, 5, 6];
  var DEMOS = {
    start: {
      title: 'Агент «Старт»: рабочее место на компьютере и уведомления на телефоне',
      w: 1280, h: 720,
      steps: [
        ['Задача принята', 'Агент получил поручение и разбирает его по шагам.'],
        ['Файл скачан', 'Нашёл письмо, скачал вложение и читает таблицу.'],
        ['Вопрос вам', 'Спорный момент агент выносит на ваше решение, вопрос приходит и на телефон.'],
        ['Работа после ответа', 'Вы ответили кнопкой, агент продолжает с учётом вашего решения.'],
        ['Готово к проверке', 'Ответ подготовлен, отправка только после вашего «да».'],
        ['Готово', 'Результат лежит в папке, итог виден на телефоне.']
      ]
    },
    max: {
      title: 'Агент в MAX: голосовая задача в чате и готовый файл',
      w: 1280, h: 960,
      steps: [
        ['Голосовое отправлено', 'Задачу говорите в чате MAX, как обычное сообщение.'],
        ['Агент принял задачу', 'Агент подтверждает задачу и берётся за неё на вашем компьютере.'],
        ['Разбор предложений', 'Ход работы виден в чате по пунктам.'],
        ['Файл в чате', 'Готовая таблица приходит в тот же чат.'],
        ['Отправить?', 'Прежде чем что-то отправить, агент спрашивает вас.'],
        ['Отправлено', 'После вашего «Да» ответ уходит адресату.']
      ]
    },
    vip: {
      title: 'Агент VIP: цепочка от письма до отправки',
      w: 1280, h: 960,
      steps: [
        ['Письмо скачивается', 'Агент сам забирает письмо с почты.'],
        ['Письмо скачано', 'Письмо и вложение уже у агента.'],
        ['Вложение разобрано', 'Данные из вложения собраны, ответ готовится.'],
        ['На проверку', 'Готовый ответ ждёт вашего решения.'],
        ['«Да» и отправка', 'После вашего «Да» агент отправляет ответ.'],
        ['Отправлено', 'Цепочка закрыта: ничего не пришлось собирать вручную.']
      ]
    }
  };

  if (!document.querySelector('link[href*="/assets/agent-demo.css"]')) {
    var link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = '/assets/agent-demo.css?v=20261206-f1';
    document.head.appendChild(link);
  }

  var reduce = false;
  try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { /* optional */ }

  var root = null, state = { key: '', i: 0, playing: false, timer: 0, last: null };
  var $ = function (id) { return document.getElementById(id); };
  var el = function (tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  var src = function (key, i, small) {
    return '/assets/demo/' + key + '-0' + (i + 1) + (small ? '_720' : '') + '.webp';
  };

  function build() {
    root = el('div', 'agd');
    root.hidden = true;
    root.setAttribute('role', 'dialog');
    root.setAttribute('aria-modal', 'true');
    root.setAttribute('aria-labelledby', 'agd-title');
    root.innerHTML =
      '<div class="agd-in">' +
        '<button class="agd-close" id="agd-close" type="button" aria-label="Закрыть демонстрацию">×</button>' +
        '<p class="agd-kicker">Демонстрация на вымышленных данных</p>' +
        '<h2 class="agd-title" id="agd-title"></h2>' +
        '<div class="agd-stage">' +
          '<figure class="agd-fig"><img id="agd-img" alt="" decoding="async" /></figure>' +
          '<div class="agd-side">' +
            '<ol class="agd-steps" id="agd-steps"></ol>' +
            '<p class="agd-cap" id="agd-cap" aria-live="polite"></p>' +
            '<div class="agd-ctrls">' +
              '<button class="agd-btn" id="agd-prev" type="button" aria-label="Предыдущий кадр">Назад</button>' +
              '<button class="agd-btn" id="agd-play" type="button">Пауза</button>' +
              '<button class="agd-btn" id="agd-next" type="button" aria-label="Следующий кадр">Дальше</button>' +
            '</div>' +
            '<p class="agd-cta"><a class="agd-link" id="agd-cta" href="#tarify">К тарифам</a></p>' +
          '</div>' +
        '</div>' +
      '</div>';
    document.body.appendChild(root);
    $('agd-close').addEventListener('click', close);
    root.addEventListener('click', function (e) { if (e.target === root) close(); });
    $('agd-prev').addEventListener('click', function () { pause(); go(state.i - 1); });
    $('agd-next').addEventListener('click', function () { pause(); go(state.i + 1); });
    $('agd-play').addEventListener('click', function () { if (state.playing) pause(); else play(); });
    $('agd-cta').addEventListener('click', close);
    document.addEventListener('keydown', onKey);
  }

  function onKey(e) {
    if (!root || root.hidden) return;
    if (e.key === 'Escape') { e.preventDefault(); close(); return; }
    if (e.key === 'ArrowRight') { pause(); go(state.i + 1); return; }
    if (e.key === 'ArrowLeft') { pause(); go(state.i - 1); return; }
    if (e.key === 'Tab') {
      var f = Array.prototype.slice.call(root.querySelectorAll('button,a[href]')).filter(function (n) { return !n.disabled && n.offsetParent !== null; });
      if (!f.length) return;
      var first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  }

  function go(i) {
    var d = DEMOS[state.key];
    var n = d.steps.length;
    state.i = (i + n) % n;
    var img = $('agd-img');
    img.width = d.w; img.height = d.h;
    img.srcset = src(state.key, state.i, true) + ' 720w, ' + src(state.key, state.i, false) + ' 1280w';
    img.sizes = '(max-width: 900px) 92vw, 720px';
    img.src = src(state.key, state.i, false);
    img.alt = 'Кадр ' + (state.i + 1) + ' из ' + n + '. ' + d.steps[state.i][0] + '.';
    $('agd-cap').textContent = d.steps[state.i][1];
    Array.prototype.forEach.call($('agd-steps').children, function (li, k) {
      li.classList.toggle('on', k === state.i);
      li.classList.toggle('done', k < state.i);
      if (k === state.i) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current');
    });
  }

  function tick() {
    state.timer = 0;
    if (!state.playing) return;
    if (state.i >= DEMOS[state.key].steps.length - 1) { pause(); return; }
    go(state.i + 1);
    state.timer = setTimeout(tick, 3200);
  }
  function play() {
    state.playing = true;
    $('agd-play').textContent = 'Пауза';
    if (state.i >= DEMOS[state.key].steps.length - 1) go(0);
    clearTimeout(state.timer);
    state.timer = setTimeout(tick, 3200);
  }
  function pause() {
    state.playing = false;
    clearTimeout(state.timer);
    state.timer = 0;
    if ($('agd-play')) $('agd-play').textContent = 'Играть';
  }

  function open(key, from) {
    if (!DEMOS[key]) return;
    if (!root) build();
    state.key = key; state.last = from || document.activeElement;
    var d = DEMOS[key];
    $('agd-title').textContent = d.title;
    var list = $('agd-steps');
    list.innerHTML = '';
    d.steps.forEach(function (s, k) {
      var li = el('li', 'agd-step');
      var b = el('button', 'agd-step-btn', s[0]);
      b.type = 'button';
      b.addEventListener('click', function () { pause(); go(k); });
      li.appendChild(b);
      list.appendChild(li);
    });
    root.hidden = false;
    document.body.style.overflow = 'hidden';
    go(0);
    $('agd-close').focus();
    if (reduce) pause(); else play();
  }

  function close() {
    if (!root || root.hidden) return;
    pause();
    root.hidden = true;
    document.body.style.overflow = '';
    if (state.last && state.last.focus) state.last.focus();
  }

  triggers.forEach(function (t) {
    t.addEventListener('click', function (e) { e.preventDefault(); open(t.getAttribute('data-demo'), t); });
  });
  window.__agentDemo = { open: open, close: close };
})();
