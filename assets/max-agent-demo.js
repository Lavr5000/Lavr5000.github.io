/* Демонстрация «Универсального агента в мессенджере MAX» (без внешних запросов).
 * Сценарий основан на реальном пульте Jarvis в MAX: задача голосом/текстом -> живой чек-лист хода ->
 * вопрос с кнопками -> короткий итог и готовый файл. */
(function () {
  'use strict';
  var trigger = document.querySelector('[data-max-demo]');
  if (!trigger) return;

  if (!document.querySelector('link[href*="/assets/max-agent-demo.css"]')) {
    var link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = '/assets/max-agent-demo.css?v=20261204-m4';
    document.head.appendChild(link);
  }

  var host = document.createElement('div');
  host.className = 'maxdemo';
  host.innerHTML =
    '<div class="modal" id="maxd-modal" hidden role="dialog" aria-modal="true" aria-label="Демонстрация агента в MAX">' +
      '<button class="close" id="maxd-close" type="button" aria-label="Закрыть">×</button>' +
      '<div class="stage">' +
        '<div class="phone">' +
          '<div class="screen" id="maxd-screen">' +
            '<div class="notch"></div>' +
            '<div class="sbar"><span>14:12</span><span>MAX · 4G</span></div>' +
            '<div class="chead"><div class="ava">AI</div><div><b>Личный агент</b><span>в сети · работает с ПК</span></div></div>' +
            '<div class="feed" id="maxd-feed" aria-live="polite"></div>' +
            '<div class="inputbar"><span class="mic" id="maxd-mic">🎤</span><span class="f" id="maxd-inp">Сообщение или голос</span><span class="send" id="maxd-send">➤</span></div>' +
          '</div>' +
        '</div>' +
        '<div class="rail">' +
          '<h3>Агент в мессенджере MAX</h3>' +
          '<div id="maxd-steps"></div>' +
          '<p class="rail-note">Сценарий на примере реального пульта</p>' +
          '<div class="ctrls">' +
            '<button class="btn" id="maxd-pause" type="button">⏸ Пауза</button>' +
            '<button class="btn" id="maxd-fast" type="button">⏩ Быстрее</button>' +
            '<button class="btn" id="maxd-again" type="button">↺ Сначала</button>' +
          '</div>' +
        '</div>' +
      '</div>' +
    '</div>';
  document.body.appendChild(host);

  var modal = document.getElementById('maxd-modal');
  var feed = document.getElementById('maxd-feed');
  var inp = document.getElementById('maxd-inp');
  var mic = document.getElementById('maxd-mic');
  var sendBtn = document.getElementById('maxd-send');
  var stepsBox = document.getElementById('maxd-steps');

  var STEPS = [
    'Ставите задачу голосом или текстом',
    'Видите ход в одном чек-листе',
    'Отвечаете на уточнение кнопкой',
    'Получаете итог и готовый файл'
  ];

  var reduce = false;
  try { reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}

  var run = 0;
  var speed = 1;
  var paused = false;
  var clock = 0;
  var lastFocus = null;
  window.__maxDemoStats = { chipPressed: 0, done: false };

  function Stale() {}
  function wait(ms, id) {
    return new Promise(function (res, rej) {
      var left = reduce ? Math.min(ms, 40) : ms;
      var last = performance.now();
      (function tick() {
        if (id !== run) return rej(new Stale());
        var now = performance.now();
        if (!paused) left -= (now - last) * speed;
        last = now;
        if (left <= 0) return res();
        setTimeout(tick, 25);
      })();
    });
  }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function nowTime() {
    var m = 12 + Math.floor(clock / 2);
    clock++;
    return '14:' + (m < 10 ? '0' : '') + m;
  }
  function scrollEnd() {
    feed.scrollTop = feed.scrollHeight;
    requestAnimationFrame(function () { feed.scrollTop = feed.scrollHeight; });
  }
  function add(node) {
    feed.appendChild(node);
    scrollEnd();
    return node;
  }
  function step(n) {
    stepsBox.querySelectorAll('.dstep').forEach(function (d) {
      var k = +d.dataset.s;
      d.classList.toggle('on', k === n);
      d.classList.toggle('done', k < n);
    });
  }
  function buildRail() {
    stepsBox.innerHTML = '';
    STEPS.forEach(function (t, i) {
      var d = el('div', 'dstep');
      d.dataset.s = String(i + 1);
      d.appendChild(el('span', 'n', String(i + 1)));
      d.appendChild(document.createTextNode(t));
      stepsBox.appendChild(d);
    });
  }
  function bubble(side, text) {
    var m = el('div', 'msg ' + side);
    m.appendChild(document.createTextNode(text));
    m.appendChild(el('span', 't', nowTime()));
    return add(m);
  }
  async function typing(ms, id) {
    var t = add(el('div', 'msg in typing'));
    t.innerHTML = '<i></i><i></i><i></i>';
    await wait(ms || 650, id);
    t.remove();
  }
  async function sendVoice(transcript, id) {
    mic.classList.add('on');
    inp.textContent = 'Запись голоса… 0:11';
    inp.classList.add('typing-in');
    await wait(800, id);
    mic.classList.remove('on');
    inp.textContent = 'Сообщение или голос';
    inp.classList.remove('typing-in');

    var m = el('div', 'msg out');
    var row = el('div', 'voice-row');
    row.appendChild(el('span', null, '▶'));
    var bars = el('span', 'voice-bars');
    for (var i = 0; i < 6; i++) bars.appendChild(el('i'));
    row.appendChild(bars);
    row.appendChild(el('span', null, '0:11'));
    m.appendChild(row);
    m.appendChild(el('span', 'voice-tr', transcript));
    m.appendChild(el('span', 't', nowTime()));
    return add(m);
  }
  function renderChecklist(title, rows) {
    var m = el('div', 'msg in pin');
    var tag = el('span', 'pin-tag', 'Закреплено · ход работы');
    var head = el('div');
    head.appendChild(el('strong', null, title));
    var list = el('div', 'todo-list');
    var nodes = rows.map(function (txt) {
      var item = el('div', 'todo-item');
      var ico = el('span', 'todo-ico', '☐');
      item.appendChild(ico);
      item.appendChild(el('span', null, txt));
      list.appendChild(item);
      return { item: item, ico: ico };
    });
    m.appendChild(tag);
    m.appendChild(head);
    m.appendChild(list);
    m.appendChild(el('span', 't', nowTime()));
    add(m);
    return {
      head: head.firstChild,
      set: function (idx, state) {
        var r = nodes[idx];
        r.item.classList.remove('is-run', 'is-done');
        if (state === 'run') {
          r.item.classList.add('is-run');
          r.ico.textContent = '⏳';
        } else if (state === 'done') {
          r.item.classList.add('is-done');
          r.ico.textContent = '✅';
        } else {
          r.ico.textContent = '☐';
        }
        scrollEnd();
      }
    };
  }
  async function clarify(question, options, pickIdx, id) {
    var q = bubble('in', question);
    var wrap = add(el('div', 'chips'));
    var btns = options.map(function (label) { return wrap.appendChild(el('span', 'chip', label)); });
    await wait(950, id);
    var b = btns[pickIdx];
    b.classList.add('tap');
    await wait(350, id);
    b.classList.add('sel');
    window.__maxDemoStats.chipPressed += 1;
    await wait(350, id);
    wrap.remove();
    q.firstChild.nodeValue = question + '\nОтвет: ' + options[pickIdx];
    bubble('out', options[pickIdx]);
  }
  function syncPause() {
    document.getElementById('maxd-pause').textContent = paused ? '▶ Дальше' : '⏸ Пауза';
  }

  async function runScenario(id) {
    window.__maxDemoStats = { chipPressed: 0, done: false };
    step(1);
    add(el('div', 'msg sys', 'Связь через MAX · работает при «белых списках»'));
    await wait(450, id);
    await sendVoice('Разбери папку «Договоры_Декабрь», сверь даты оплаты и собери сводку в Excel.', id);
    await wait(450, id);

    step(2);
    await typing(550, id);
    var board = renderChecklist('⏳ Принял, работаю', [
      'Прочитать файлы в папке на ПК',
      'Сверить суммы и сроки оплаты',
      'Собрать сводную таблицу Excel'
    ]);
    board.set(0, 'run');
    await wait(700, id);
    board.set(0, 'done');
    board.set(1, 'run');
    await wait(700, id);

    step(3);
    await clarify(
      'В договоре № 14 две даты окончания: 20.12 и 28.12 по допсоглашению. Что ставить в таблицу?',
      ['28.12 по допсоглашению', 'Обе даты с пометкой', 'Свой ответ'],
      1,
      id
    );
    await wait(400, id);
    board.set(1, 'done');
    board.set(2, 'run');
    await wait(750, id);
    board.set(2, 'done');
    board.head.textContent = '✅ Готово';

    step(4);
    await typing(500, id);
    var sum = el('div', 'msg in');
    var box = el('div', 'sum-box');
    box.appendChild(el('b', null, 'Итог: проверено 4 договора'));
    box.appendChild(el('span', null, 'Сделано: сверены суммы и сроки оплаты, по № 14 отмечены обе даты.'));
    box.appendChild(el('span', null, 'Исполнитель: рабочий агент на вашем ПК.'));
    sum.appendChild(box);
    sum.appendChild(el('span', 't', nowTime()));
    add(sum);

    var fm = el('div', 'msg in');
    var f = el('div', 'file');
    f.appendChild(el('span', 'ic', 'XLSX'));
    var fd = el('div');
    fd.appendChild(el('b', null, 'Сводка_договоров.xlsx'));
    fd.appendChild(el('small', null, 'таблица готова и сохранена на ПК · 28 КБ'));
    f.appendChild(fd);
    fm.appendChild(f);
    fm.appendChild(el('span', 't', nowTime()));
    add(fm);
    await wait(500, id);

    step(99);
    var end = el('div', 'endcard');
    end.appendChild(el('b', null, 'Скоро запуск'));
    end.appendChild(el('p', null, 'Подключим агента на ваш компьютер с подпиской на модель (GLM / Z.ai или DeepSeek) и работой через MAX.'));
    var btns = el('div', 'btns');
    var ask = el('a', 'btn btn-main', 'Узнать о запуске');
    ask.href = '#contact';
    ask.onclick = function () { close(); };
    var replay = el('button', 'btn', '↺ Повторить');
    replay.type = 'button';
    replay.onclick = function () { start(); };
    btns.appendChild(ask);
    btns.appendChild(replay);
    end.appendChild(btns);
    add(end);
    window.__maxDemoStats.done = true;
  }

  function start() {
    run++;
    var id = run;
    paused = false;
    speed = 1;
    clock = 0;
    syncPause();
    document.getElementById('maxd-fast').textContent = '⏩ Быстрее';
    feed.innerHTML = '';
    inp.textContent = 'Сообщение или голос';
    inp.classList.remove('typing-in');
    mic.classList.remove('on');
    sendBtn.classList.remove('on');
    buildRail();
    runScenario(id).catch(function (err) {
      if (!(err instanceof Stale)) throw err;
    });
  }

  function open() {
    lastFocus = document.activeElement;
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
    document.getElementById('maxd-close').focus();
    start();
  }
  function close() {
    run++;
    modal.hidden = true;
    document.body.style.overflow = '';
    if (lastFocus) lastFocus.focus();
  }

  trigger.addEventListener('click', open);
  document.getElementById('maxd-close').addEventListener('click', close);
  modal.addEventListener('click', function (e) { if (e.target === modal) close(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !modal.hidden) close(); });
  document.getElementById('maxd-again').addEventListener('click', start);
  document.getElementById('maxd-pause').addEventListener('click', function () { paused = !paused; syncPause(); });
  document.getElementById('maxd-fast').addEventListener('click', function () {
    speed = speed === 1 ? 6 : 1;
    this.textContent = speed === 1 ? '⏩ Быстрее' : '⏵ Обычно';
  });
})();
