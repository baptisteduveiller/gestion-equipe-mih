// Carte « notifications » des applications mobiles (organisateurs et bénévoles) :
// un bouton pour les activer, un autre pour les couper. Sur iPhone, il faut d'abord
// ajouter l'application à l'écran d'accueil.
(function () {
  const card = document.getElementById("push-card");
  if (!card) return;
  const text = document.getElementById("push-text");
  const btn = document.getElementById("push-btn");
  const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent);
  const standalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;

  function toKey(b64) {
    const raw = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from([...raw].map(c => c.charCodeAt(0)));
  }

  function show(message, label, handler) {
    card.classList.remove("hidden");
    text.textContent = message;
    btn.classList.toggle("hidden", !label);
    btn.textContent = label || "";
    btn.onclick = handler || null;
  }

  async function currentSubscription() {
    const reg = await navigator.serviceWorker.ready;
    return reg.pushManager.getSubscription();
  }

  async function enable() {
    btn.disabled = true;
    try {
      const perm = await Notification.requestPermission();
      if (perm !== "granted") return refresh();
      const reg = await navigator.serviceWorker.ready;
      const { publicKey } = await apiFetch("/api/push/vapid-public-key");
      const sub = (await reg.pushManager.getSubscription()) ||
        (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toKey(publicKey) }));
      await apiFetch("/api/push/subscribe", { method: "POST", body: JSON.stringify(sub.toJSON()) });
      showToast("C'est activé, tu seras prévenu(e) !");
    } catch (e) {
      showToast("Ça n'a pas pris. Réessaie dans un instant.");
    }
    btn.disabled = false;
    refresh();
  }

  async function disable() {
    btn.disabled = true;
    try {
      const sub = await currentSubscription();
      if (sub) {
        await apiFetch("/api/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint: sub.endpoint }) });
        await sub.unsubscribe();
      }
    } catch (e) {}
    btn.disabled = false;
    refresh();
  }

  async function refresh() {
    if (!supported) {
      if (isIOS && !standalone) {
        show("Pour être prévenu(e) sur ton iPhone, ajoute d'abord l'application à ton écran d'accueil (bouton Partager, puis « Sur l'écran d'accueil »), puis rouvre-la depuis l'icône.");
      }
      return;
    }
    if (Notification.permission === "denied") {
      show("Les notifications sont coupées pour ce site. Tu peux les remettre dans les réglages de ton téléphone.");
      return;
    }
    let sub = null;
    try { sub = await currentSubscription(); } catch (e) {}
    if (sub && Notification.permission === "granted") {
      apiFetch("/api/push/subscribe", { method: "POST", body: JSON.stringify(sub.toJSON()) }).catch(() => {});  // garde le lien avec la personne connectée
      show("🔔 Tu es prévenu(e) sur ce téléphone.", "Couper", disable);
    } else {
      show("🔔 Reçois un petit message quand ça bouge dans tes tâches.", "Activer les notifications", enable);
    }
  }

  document.addEventListener("DOMContentLoaded", refresh);  // app.js (apiFetch) est chargé après la carte
})();
