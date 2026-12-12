// Bénévoles sur téléphone (organisateurs) : accueillir les candidats, retrouver une fiche.
let mbVolunteers = [];
let mbOpenId = null;
const mbTasks = {};     // tâches par bénévole (chargées à l'ouverture de la fiche)
const mbThreads = {};   // derniers messages par tâche
let mbOpenThread = null;

function bEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function bWhen(iso) {
  if (!iso) return "";
  return new Date(iso + "Z").toLocaleDateString("fr-BE", { day: "numeric", month: "short" });
}

function bNorm(s) { return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }

function bAppCard(a) {
  return `
  <div class="v-card">
    <div class="v-row" style="border:0;padding-top:0"><strong>${bEsc(a.name)}</strong><span class="v-muted">${bWhen(a.created_at)}</span></div>
    <div class="v-muted">${bEsc(a.email)}${a.phone ? " · " + bEsc(a.phone) : ""}</div>
    ${a.availability ? `<div class="v-line">📅 ${bEsc(a.availability)}</div>` : ""}
    ${a.wishes ? `<div class="v-line">🛠️ ${bEsc(a.wishes)}</div>` : ""}
    <div style="margin-top:12px"><button type="button" class="v-btn v-btn--primary b-accept" data-id="${a.id}" data-name="${bEsc(a.name)}"><span aria-hidden="true">🤝</span> Accueillir dans l'équipe</button></div>
    <div style="margin-top:4px"><button type="button" class="v-link-btn b-refuse" data-id="${a.id}" style="color:var(--mih-ink-soft)">Pas cette fois</button></div>
  </div>`;
}

async function bLoadApps() {
  const box = document.getElementById("mb-apps");
  let rows = [];
  try { rows = await apiFetch("/api/volunteer-applications"); } catch (e) { return; }
  const pending = rows.filter(a => a.status === "new");
  if (!pending.length) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="v-section">🙋 ${pending.length === 1 ? "Quelqu'un a envie" : pending.length + " personnes ont envie"} de donner un coup de main</div>` + pending.map(bAppCard).join("");
}

const B_STATUS = { confirmed: "Confirmé(e)", to_confirm: "À confirmer", unavailable: "Pas disponible" };

function bDay(iso) {
  return new Date(iso + "T00:00:00").toLocaleDateString("fr-BE", { weekday: "short", day: "numeric", month: "short" });
}

function bSlot(t) {
  let when = "Date à définir";
  if (t.start_date) when = t.end_date && t.end_date !== t.start_date ? `${bDay(t.start_date)} → ${bDay(t.end_date)}` : bDay(t.start_date);
  const hours = t.start_time ? t.start_time.slice(0, 5) + (t.end_time ? " – " + t.end_time.slice(0, 5) : "") : "";
  return when + (hours ? " · " + hours : "");
}

function bThread(taskId) {
  const msgs = mbThreads[taskId];
  if (!msgs) return '<div class="v-muted" style="padding:6px 0">Un petit instant…</div>';
  const last = msgs.slice(-5);
  const body = last.length ? last.map(m => {
    const time = new Date(m.created_at + (m.created_at.endsWith("Z") ? "" : "Z")).toLocaleString("fr-BE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    return `<div class="v-msg"><small>${bEsc(m.author_name)} · ${time}</small>${bEsc(m.content)}</div>`;
  }).join("") : '<div class="v-muted" style="padding:6px 0">Personne n\'a encore écrit sur cette tâche.</div>';
  const more = msgs.length > 5 ? `<div class="v-muted" style="margin-bottom:4px">Les 5 derniers messages sur ${msgs.length}</div>` : "";
  return `<div class="v-chat" style="max-height:none;margin-top:8px">${more}${body}</div>
    <a class="v-link-btn" href="/m/chat?task_id=${taskId}" style="display:inline-block;padding-left:0">💬 Ouvrir la discussion pour répondre →</a>`;
}

function bTasks(v) {
  const list = mbTasks[v.id];
  if (!v.assignment_count) return '<div class="v-line v-muted">Pas encore de tâche pour ' + bEsc((v.name || "").split(" ")[0]) + ".</div>";
  if (!list) return '<div class="v-muted">Un petit instant…</div>';
  return list.map(t => {
    const open = mbOpenThread === t.task_id;
    return `<div class="b-task">
      <div class="v-row" style="border:0;padding:8px 0 0;align-items:flex-start">
        <span><strong>${bEsc(t.task_name)}</strong><br><span class="v-muted">🗓️ ${bEsc(bSlot(t))}</span></span>
        <span class="v-chip ${t.availability_status === "confirmed" ? "v-chip--ok" : ""}">${B_STATUS[t.availability_status] || ""}</span>
      </div>
      <button type="button" class="v-link-btn b-thread" data-task="${t.task_id}" style="padding-left:0">💬 ${open ? "Masquer la discussion" : "Voir ce qui se dit"}</button>
      ${open ? bThread(t.task_id) : ""}
    </div>`;
  }).join("");
}

function bCard(v) {
  const open = mbOpenId === v.id;
  const first = (v.name || "").split(" ")[0];
  return `
  <div class="v-card m-task${open ? " open" : ""}">
    <button type="button" class="m-task-head b-head" data-id="${v.id}" aria-expanded="${open}">
      <span class="m-task-name">${bEsc(v.name)}</span>
      <span class="m-task-meta">${v.assignment_count ? v.assignment_count + " tâche" + (v.assignment_count > 1 ? "s" : "") : "Pas encore de tâche"}</span>
    </button>
    ${open ? `
    <div class="m-steps">
      <div class="v-section" style="margin:10px 0 0">Ses tâches</div>
      ${bTasks(v)}
      ${v.skills ? `<div class="v-line">🛠️ ${bEsc(v.skills)}</div>` : ""}
      ${v.notes ? `<div class="v-line" style="white-space:pre-wrap">📝 ${bEsc(v.notes)}</div>` : ""}
      ${v.unavailabilities.length ? `<div class="v-line">🗓️ Pas disponible : ${v.unavailabilities.map(u => bEsc(bWhen(u.start_date + "T00:00:00") === bWhen(u.end_date + "T00:00:00") ? u.start_date : u.start_date + " → " + u.end_date)).join(", ")}</div>` : ""}
      <div style="margin-top:8px">
        ${v.phone ? `<a class="v-link-btn" href="tel:${bEsc(v.phone)}" style="display:inline-block;margin-right:14px">📞 Appeler ${bEsc(first)}</a>` : ""}
        ${v.email ? `<a class="v-link-btn" href="mailto:${bEsc(v.email)}" style="display:inline-block">✉️ Écrire</a>` : ""}
        ${!v.phone && !v.email ? '<span class="v-muted">Pas de coordonnées enregistrées.</span>' : ""}
      </div>
    </div>` : ""}
  </div>`;
}

function bRender() {
  const q = bNorm(document.getElementById("mb-search").value.trim());
  const list = q ? mbVolunteers.filter(v => bNorm(v.name).includes(q) || bNorm(v.skills).includes(q)) : mbVolunteers;
  document.getElementById("mb-count").textContent = mbVolunteers.length ? `(${mbVolunteers.length})` : "";
  document.getElementById("mb-list").innerHTML = list.length ? list.map(bCard).join("")
    : `<div class="v-card" style="text-align:center">${mbVolunteers.length ? "Personne ne correspond à cette recherche." : "Pas encore de bénévole. Les premiers arriveront bientôt !"}</div>`;
}

async function bLoad() {
  try { mbVolunteers = await apiFetch("/api/volunteers"); bRender(); }
  catch (e) { document.getElementById("mb-list").innerHTML = '<div class="v-card v-muted">Impossible de charger les bénévoles pour le moment. Réessaie dans un instant.</div>'; }
}

document.addEventListener("click", async (e) => {
  const acc = e.target.closest(".b-accept");
  if (acc) {
    try {
      await apiFetch(`/api/volunteer-applications/${acc.dataset.id}/accept`, { method: "POST" });
      showToast(`${acc.dataset.name} fait maintenant partie de l'équipe. Bienvenue !`);
      await Promise.all([bLoadApps(), bLoad()]);
    } catch (err) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
    return;
  }
  const ref = e.target.closest(".b-refuse");
  if (ref) {
    if (!confirm("Décliner gentiment cette candidature ? Rien n'est supprimé.")) return;
    try {
      await apiFetch(`/api/volunteer-applications/${ref.dataset.id}/refuse`, { method: "POST" });
      showToast("C'est noté.");
      bLoadApps();
    } catch (err) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
    return;
  }
  const head = e.target.closest(".b-head");
  if (head) {
    const id = parseInt(head.dataset.id);
    mbOpenId = mbOpenId === id ? null : id; mbOpenThread = null; bRender();
    if (mbOpenId && !mbTasks[id] && mbVolunteers.find(v => v.id === id)?.assignment_count) {
      try { mbTasks[id] = (await apiFetch(`/api/volunteers/${id}/tasks`)).sort((a, b) => (a.start_date || "9").localeCompare(b.start_date || "9")); }
      catch (err) { mbTasks[id] = []; }
      bRender();
    }
    return;
  }
  const thr = e.target.closest(".b-thread");
  if (thr) {
    const taskId = parseInt(thr.dataset.task);
    mbOpenThread = mbOpenThread === taskId ? null : taskId; bRender();
    if (mbOpenThread && !mbThreads[taskId]) {
      try { mbThreads[taskId] = await apiFetch(`/api/chat/messages?task_id=${taskId}`); } catch (err) { mbThreads[taskId] = []; }
      bRender();
    }
  }
});
document.getElementById("mb-search").addEventListener("input", () => { mbOpenId = null; bRender(); });

bLoadApps();
bLoad();
