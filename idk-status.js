// idk-status.js — id-komplekt.html while new orders are closed (2026-12-23): no form on the page. A browser that keeps
// the token of an earlier order still gets its status, the payment and the download; nobody else loads the order code.
const section = document.querySelector('[data-idk-saved]');
let saved = null;
try { saved = localStorage.getItem('av-idk:order'); } catch (_) { /* storage is optional */ }

if (section && saved) {
  import('./idk-order.js?v=20261224-closed').then(({ mountIdkOrder }) => {
    // idk-order.js holds the fields of the order form; here they are never put on the page
    const parts = new Map([
      ['form', 'form'], ['zone', 'label'], ['files', 'ul'], ['files-summary', 'p'], ['submit', 'button'],
      ['file', 'input'], ['email', 'input'], ['contact', 'input'], ['website', 'input'], ['consent', 'input']
    ].map(([name, tag]) => [`[data-idk="${name}"]`, document.createElement(tag)]));
    const root = { querySelector: sel => section.querySelector(sel) || parts.get(sel) || null };
    // false = the stored order is older than 30 days: its files are gone, nothing to show
    if (mountIdkOrder(root, { closed: true }).resume()) section.hidden = false;
  }).catch(() => {
    // the order code did not load or start: say so, or the customer of an earlier order sees nothing at all
    const message = section.querySelector('[data-idk="message"]');
    const link = document.createElement('a');
    link.href = '/#contact';
    link.textContent = 'напишите нам';
    message.dataset.state = 'bad';
    message.replaceChildren('Не удалось показать ваш заказ. Обновите страницу или ', link, '.');
    section.hidden = false;
  });
}
