/* Yandex Metrika for ai-vibes.ru (counter 113177190, added 2026-09-29).
 * Self-hosted loader because the pages' CSP forbids inline scripts; it pulls tag.js from
 * mc.yandex.ru. No Webvisor, no click map: visits, pages, sources, outbound links only.
 * Goals (JS events, configured in Metrika):
 *   download_transkribator     - click on a Transkribator GitHub releases link
 *   download_apartment_auditor - click on the Apartment Auditor RuStore link
 *   order_click                - click on an order button [data-order]; params service, place
 *   contact_max                - click on the MAX profile link; param place
 *   contact_telegram           - kept for old clicks; the site no longer links to a personal Telegram account (PO 06.12)
 *   contact_email              - click on a mailto: link; param place
 *   scene_plain                - the home-page scene has switched itself off on a device that does not keep up
 *                                (event `scene:plain` of assets/scene3.js); params at (travel 0..1), gap (ms)
 * place = id of the nearest section or dialog (hero, tarify, contact, order-dialog, ...).
 * The tariffs goal is a page-visit goal (a visit of the tariffs section on the home page) and needs no code.
 * Pageviews: init runs with `defer: true` (no automatic hit); the one and only hit is sent right after init,
 * with `referer` from the `av-ref` sessionStorage mark left by the redirect pages that replaced the retired
 * tariffs and about pages, so the original visit source survives the redirect.
 * Disclosed in privacy.html, section "Яндекс Метрика". Shows a one-time cookie notice (av-cookie-ok in localStorage).
 */
(function (w, d) {
  "use strict";
  var ID = 113177190;
  var TAG = "https://mc.yandex.ru/metrika/tag.js?id=" + ID;

  w.ym = w.ym || function () { (w.ym.a = w.ym.a || []).push(arguments); };
  w.ym.l = 1 * new Date();
  for (var i = 0; i < d.scripts.length; i++) {
    if (d.scripts[i].src === TAG) return;
  }
  var s = d.createElement("script");
  s.async = true;
  s.src = TAG;
  (d.head || d.documentElement).appendChild(s);

  w.ym(ID, "init", {
    webvisor: false,
    clickmap: false,
    trackLinks: true,
    accurateTrackBounce: true,
    defer: true
  });

  var ref = "";
  try {
    ref = sessionStorage.getItem("av-ref") || "";
    sessionStorage.removeItem("av-ref");
  } catch (e) {}
  w.ym(ID, "hit", location.href, ref ? {title: d.title, referer: ref} : {title: d.title});

  /* Cookie notice (2026-12-14): informs about Metrika cookies once, links to privacy.html#p12.
   * Built with CSSOM (el.style) because the CSP forbids inline <style> and style attributes in markup. */
  function cookieNotice() {
    try { if (localStorage.getItem("av-cookie-ok") === "1") return; } catch (e) { return; }
    if (d.getElementById("av-cookie")) return;
    var box = d.createElement("div");
    box.id = "av-cookie";
    box.setAttribute("role", "region");
    box.setAttribute("aria-label", "Уведомление о файлах cookie");
    var bs = box.style;
    bs.position = "fixed"; bs.left = "12px"; bs.right = "12px"; bs.bottom = "12px"; bs.zIndex = "2147483000";
    bs.maxWidth = "560px"; bs.margin = "0 auto"; bs.padding = "12px 14px"; bs.borderRadius = "10px";
    bs.background = "rgba(20,22,28,.96)"; bs.color = "#eef0f4"; bs.font = "14px/1.45 system-ui,sans-serif";
    bs.boxShadow = "0 6px 24px rgba(0,0,0,.35)"; bs.display = "flex"; bs.gap = "12px"; bs.alignItems = "center";
    var txt = d.createElement("span");
    txt.appendChild(d.createTextNode("Сайт использует файлы cookie Яндекс Метрики для статистики посещений. "));
    var a = d.createElement("a");
    a.href = "/privacy.html#p12"; a.textContent = "Подробнее"; a.style.color = "#9cc4ff";
    txt.appendChild(a);
    var btn = d.createElement("button");
    btn.type = "button"; btn.textContent = "Понятно";
    var ss = btn.style;
    ss.flex = "none"; ss.padding = "6px 14px"; ss.border = "0"; ss.borderRadius = "8px";
    ss.background = "#eef0f4"; ss.color = "#14161c"; ss.font = "inherit"; ss.cursor = "pointer";
    btn.addEventListener("click", function () {
      try { localStorage.setItem("av-cookie-ok", "1"); } catch (e) {}
      box.parentNode && box.parentNode.removeChild(box);
    });
    box.appendChild(txt); box.appendChild(btn);
    d.body.appendChild(box);
  }
  if (d.body) cookieNotice(); else d.addEventListener("DOMContentLoaded", cookieNotice);

  var GOALS = [
    [/github\.com\/Lavr5000\/Transkribator(?:-releases)?\/releases/i, "download_transkribator"],
    [/rustore\.ru\/catalog\/app\/com\.lavr5000xxx\.apartmentauditor/i, "download_apartment_auditor"]
  ];

  var CONTACTS = [
    [/^https:\/\/max\.ru\//i, "contact_max"],
    [/^https:\/\/t\.me\/lavr5000(?:[\/?#]|$)/i, "contact_telegram"],   // personal, not the channel
    [/^mailto:/i, "contact_email"]
  ];

  function place(el) {
    var s = el.closest("section[id], dialog[id], [role='dialog'][id]");
    return s ? s.id : "";
  }

  d.addEventListener("scene:plain", function (e) {
    w.ym(ID, "reachGoal", "scene_plain", e.detail || {});
  });

  d.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var b = t.closest("[data-order]");
    if (b) {
      w.ym(ID, "reachGoal", "order_click", { service: b.getAttribute("data-service-id") || "", place: place(b) });
      return;
    }
    var a = t.closest("a[href]");
    if (!a) return;
    for (var j = 0; j < GOALS.length; j++) {
      if (GOALS[j][0].test(a.href)) {
        w.ym(ID, "reachGoal", GOALS[j][1]);
        return;
      }
    }
    for (var k = 0; k < CONTACTS.length; k++) {
      if (CONTACTS[k][0].test(a.href)) {
        w.ym(ID, "reachGoal", CONTACTS[k][1], { place: place(a) });
        return;
      }
    }
  }, true);
})(window, document);
