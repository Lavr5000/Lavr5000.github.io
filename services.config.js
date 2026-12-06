/* services.config.js — switches of the service payment flow (read by assets/pay.js).
 *
 * enabled        false: every [data-pay] button reads «Заказать …» and opens the request dialog
 *                (message channels, no API call). true: the button opens the payment dialog and
 *                the order goes to the order API. Turned on only after the PO has approved the
 *                offer terms and the consent text, and after the server-side switch is on.
 * consentVersion must match the version accepted by the backend for the setup services.
 * consentVersions per-service override {serviceId: version}; the matching text lives in the shared payment
 *                dialog as [data-consent-for="<serviceId>"] (scripts/build_chrome.py) and its sha256 is checked by
 *                the backend. setup-start: offer 1.15, consent setup-v3-2026-12 (tests/fixtures/soglasie-setup-v3.txt): two
 *                checkboxes - the offer and, separately, personal data (152-FZ); the hash is taken over both texts.
 * consentAlias {serviceId: otherServiceId}: the product shows the consent texts of the other one (the «Agent in MAX» uses the
 *                texts of «Start»: the same three ticks - offer, personal data, remote access).
 * heldServices  ids that keep the request dialog even when `enabled` is true (their button reads «Заказать …»).
 *                Branch start/autosale: every paid service is held, INCLUDING setup-start (the front is rolled out
 *                first). Branch start/autosale-release removes only "setup-start" — the last step of the rollout
 *                (PLAN E11 step 8). "setup-vip" is also forbidden in assets/pay.js (NEVER_PAY): no payment, ever,
 *                from this version of the site.
 *               "setup-rieltor" is held until the backend switch RIELTOR_ENABLED is on (DEPLOY-RIELTOR.md).
 * allowedPayHosts the only hosts pay.js will navigate to.
 */
window.AI_PAY = {
  enabled: true,
  api: "https://api.ai-vibes.ru",
  consentVersion: "setup-v1-2026-10",
  consentVersions: { "setup-start": "setup-v4-2026-12", "setup-max-agent": "setup-v4-2026-12" },
  consentAlias: { "setup-max-agent": "setup-start" },
  // setup-start payment open (PO 2026-12-04, M6-4-B); vip and realtor stay on a request; the Agent in MAX is «Записаться» until the PO
  // opens it after test T2 (decision R-3): the backend flag enabled=false and this line go together; a test link (?product=&tp=) still opens its dialog
  heldServices: ["setup-vip", "setup-rieltor", "setup-max-agent"],
  allowedPayHosts: ["securepay.tinkoff.ru", "pay.tbank-online.com"],
  timeoutMs: 15000
};
