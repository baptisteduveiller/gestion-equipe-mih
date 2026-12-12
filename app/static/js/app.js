function showToast(message, kind = "info") {
  const container = document.getElementById("toast-container");
  if (!container) { alert(message); return; }
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 5000);
}

async function apiFetch(url, options = {}) {
  const opts = Object.assign({ headers: { "Content-Type": "application/json" } }, options);
  const res = await fetch(url, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try { const j = await res.json(); detail = j.detail || JSON.stringify(j); } catch (e) {}
    throw new Error(detail);
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res.text();
}

// Enregistrement du service worker (PWA)
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/service-worker.js").catch(() => {});
  });
}

// ---- Bandeau d'aide à l'installation PWA, adapté à l'appareil ----
(function setupInstallBanner() {
  const banner = document.getElementById("pwa-install-banner");
  if (!banner) return;

  const isStandalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  if (isStandalone) return;
  if (localStorage.getItem("pwa_install_dismissed") === "1") return;

  const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent) && !window.MSStream;
  const textEl = document.getElementById("pwa-install-text");
  const actionBtn = document.getElementById("pwa-install-action");
  const dismissBtn = document.getElementById("pwa-install-dismiss");

  let deferredPrompt = null;

  if (isIOS) {
    textEl.textContent = "📲 Installez cette application : appuyez sur le bouton Partager (⬆️) puis « Sur l'écran d'accueil ».";
    banner.classList.remove("hidden");
  } else {
    textEl.textContent = "📲 Installez cette application pour un accès plus rapide (menu du navigateur ⋮ → « Installer l'application » ou « Ajouter à l'écran d'accueil »).";
    banner.classList.remove("hidden");
    window.addEventListener("beforeinstallprompt", (e) => {
      e.preventDefault();
      deferredPrompt = e;
      actionBtn.classList.remove("hidden");
    });
    actionBtn.addEventListener("click", async () => {
      if (!deferredPrompt) return;
      deferredPrompt.prompt();
      await deferredPrompt.userChoice;
      deferredPrompt = null;
      actionBtn.classList.add("hidden");
      banner.classList.add("hidden");
    });
  }

  dismissBtn.addEventListener("click", () => {
    banner.classList.add("hidden");
    localStorage.setItem("pwa_install_dismissed", "1");
  });

  window.addEventListener("appinstalled", () => {
    banner.classList.add("hidden");
    localStorage.setItem("pwa_install_dismissed", "1");
  });
})();

// ---- Sourdine d'une tâche (plus de notification pour ses messages) ----
let _mutedTaskIds = null;
async function loadMutedTasks() {
  if (_mutedTaskIds) return _mutedTaskIds;
  try { _mutedTaskIds = new Set((await apiFetch("/api/push/muted")).task_ids); }
  catch (e) { _mutedTaskIds = new Set(); }
  return _mutedTaskIds;
}

// Branche un bouton sur une tâche : « Mettre en sourdine » / « Réactiver les notifications ».
async function bindMuteButton(btn, taskId) {
  if (!btn) return;
  if (!taskId) { btn.classList.add("hidden"); return; }
  const muted = await loadMutedTasks();
  const paint = () => {
    btn.textContent = muted.has(taskId) ? "🔔 Réactiver les notifications" : "🔕 Mettre en sourdine";
    btn.title = muted.has(taskId) ? "Cette tâche est en sourdine" : "Ne plus recevoir de notification pour cette tâche";
  };
  btn.classList.remove("hidden");
  paint();
  btn.onclick = async (ev) => {
    if (ev) ev.preventDefault();
    const mute = !muted.has(taskId);
    try {
      await apiFetch("/api/push/mute", { method: "POST", body: JSON.stringify({ task_id: taskId, muted: mute }) });
      mute ? muted.add(taskId) : muted.delete(taskId);
      paint();
      showToast(mute ? "C'est en sourdine. Les @mentions te parviendront toujours." : "Tu seras de nouveau prévenu(e).");
    } catch (e) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
  };
}
