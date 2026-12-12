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


// ---- Proposition de noms quand on tape « @ » (tous les chats) ----
const _mentionCache = {};
function _plain(s) { return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }

async function _mentionPeople(taskId) {
  const key = taskId || "general";
  if (!_mentionCache[key]) {
    try { _mentionCache[key] = await apiFetch("/api/chat/mentionable" + (taskId ? "?task_id=" + taskId : "")); }
    catch (e) { _mentionCache[key] = []; }
    setTimeout(() => delete _mentionCache[key], 60000);  // la composition d'une tâche peut changer
  }
  return _mentionCache[key];
}

function attachMentions(input, getTaskId) {
  if (!input || input._mentions) return;
  input._mentions = true;
  const pop = document.createElement("div");
  pop.className = "mention-pop hidden";
  pop.setAttribute("role", "listbox");
  document.body.appendChild(pop);
  let items = [], active = 0;

  const hide = () => { pop.classList.add("hidden"); items = []; };
  const query = () => {
    const before = input.value.slice(0, input.selectionStart);
    const m = before.match(/(?:^|\s)@([^@\n]{0,30})$/);
    return m ? m[1] : null;
  };
  const place = () => {
    const r = input.getBoundingClientRect();
    const w = Math.min(320, window.innerWidth - 16);
    pop.style.width = w + "px";
    pop.style.left = Math.min(Math.max(8, r.left), window.innerWidth - w - 8) + "px";
    pop.style.bottom = (window.innerHeight - r.top + 6) + "px";
  };
  const paint = () => {
    pop.innerHTML = items.map((p, i) => `<div class="mention-pop-item${i === active ? " active" : ""}" role="option" data-i="${i}">
      <strong>${p.name.replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]))}</strong><small>${p.hint}</small></div>`).join("");
    place();
    pop.classList.remove("hidden");
  };
  const choose = (i) => {
    const p = items[i]; if (!p) return;
    const pos = input.selectionStart;
    const before = input.value.slice(0, pos).replace(/@([^@\n]{0,30})$/, "@" + p.name + " ");
    input.value = before + input.value.slice(pos);
    input.setSelectionRange(before.length, before.length);
    hide(); input.focus();
  };
  const refresh = async () => {
    const q = query();
    if (q === null) { hide(); return; }
    const people = await _mentionPeople(getTaskId());
    const nq = _plain(q.trimStart());
    const ranked = people.filter(p => {
      const n = _plain(p.name);
      return !nq || n.startsWith(nq) || n.split(/\s+/).some(w => w.startsWith(nq));
    });
    if (!ranked.length) { hide(); return; }
    items = ranked.slice(0, 6); active = 0; paint();
  };

  input.addEventListener("input", refresh);
  input.addEventListener("click", refresh);
  input.addEventListener("blur", () => setTimeout(hide, 150));
  input.addEventListener("keydown", (e) => {
    if (pop.classList.contains("hidden") || !items.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); active = (active + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length; paint();
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault(); e.stopImmediatePropagation(); choose(active);
    } else if (e.key === "Escape") { hide(); }
  }, true);
  pop.addEventListener("pointerdown", (e) => {
    const el = e.target.closest(".mention-pop-item");
    if (el) { e.preventDefault(); choose(+el.dataset.i); }
  });
  window.addEventListener("resize", () => { if (!pop.classList.contains("hidden")) place(); });
}

// Insère « @ » dans le champ (bouton @ des téléphones) et ouvre la liste.
function insertAtSign(input) {
  if (!input) return;
  const pos = input.selectionStart ?? input.value.length;
  const needSpace = pos > 0 && !/\s/.test(input.value[pos - 1]);
  const ins = (needSpace ? " " : "") + "@";
  input.value = input.value.slice(0, pos) + ins + input.value.slice(pos);
  input.setSelectionRange(pos + ins.length, pos + ins.length);
  input.focus();
  input.dispatchEvent(new Event("input"));
}

document.addEventListener("DOMContentLoaded", () => {
  attachMentions(document.getElementById("chat-input"), () => (typeof currentChannelTaskId !== "undefined" ? currentChannelTaskId : null));
  attachMentions(document.getElementById("tf-chat-input"), () => (typeof currentTaskId !== "undefined" ? currentTaskId : null));
  attachMentions(document.getElementById("mc-input"), () => (typeof mcTask !== "undefined" ? mcTask : null));
  attachMentions(document.getElementById("v-chat-input"), () => window.TASK_ID);
});
