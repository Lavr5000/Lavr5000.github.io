// idk-status.js — id-komplekt.html while new orders are closed (2026-12-23): no form on the page. A browser that keeps
// the token of an earlier order still gets its status, the payment and the download; nobody else loads the order code.
const section = document.querySelector('[data-idk-saved]');
let saved = null;
try { saved = localStorage.getItem('av-idk:order'); } catch (_) { /* storage is optional */ }

if (section && saved) {
  import('./idk-order.js?v=20261129-429').then(({ mountIdkOrder }) => {
    // idk-order.js holds the fields of the order form; here they are never put on the page
    const parts = new Map([
      ['form', 'form'], ['zone', 'label'], ['files', 'ul'], ['files-summary', 'p'], ['submit', 'button'],
      ['file', 'input'], ['email', 'input'], ['contact', 'input'], ['website', 'input'], ['consent', 'input']
    ].map(([name, tag]) => [`[data-idk="${name}"]`, document.createElement(tag)]));
    const root = { querySelector: sel => section.querySelector(sel) || parts.get(sel) || null };
    // false = the stored order is older than 30 days: its files are gone, nothing to show
    if (mountIdkOrder(root).resume()) section.hidden = false;
  });
}
