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
 * Disclosed in privacy.html, section "Яндекс Метрика".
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
