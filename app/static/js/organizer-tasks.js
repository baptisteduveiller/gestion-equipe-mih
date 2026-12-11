// Mes tâches sur téléphone (organisateurs) : ton doux, pas d'alerte rouge.
let mTasks = [];
let mCategories = [];
let mToday = "";
let mScope = "mine";
let mOpenId = null;
let mDriveOn = false;

const M_STEPS = [
  { value: 0, label: "Pas commencé" },
  { value: 25, label: "Un quart" },
  { value: 50, label: "À moitié" },
  { value: 75, label: "Presque" },
  { value: 100, label: "C'est fait !" },
];

function mEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function mDate(iso) {
  if (!iso) return "";
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("fr-BE", { day: "numeric", month: "short" });
}

function mIsMine(t) {
  return t.responsibles.some(r => r.user_id === window.CURRENT_USER_ID);
}

function mCard(t) {
  const cat = mCategories.find(c => c.id === t.category_id);
  const people = t.responsibles.map(r => mEsc(r.name)).join(", ") || "Personne pour l'instant";
  const dates = t.start_date ? `${mDate(t.start_date)}${t.end_date && t.end_date !== t.start_date ? " → " + mDate(t.end_date) : ""}` : "Date à confirmer";
  const open = mOpenId === t.id;
  return `
  <div class="v-card m-task${open ? " open" : ""}">
    <button type="button" class="m-task-head" data-id="${t.id}" aria-expanded="${open}">
      <span class="m-task-name">${mEsc(t.name)}</span>
      <span class="m-task-meta">${cat ? mEsc(cat.name) + " · " : ""}${dates}</span>
      <span class="m-bar"><span style="width:${t.progress_percent}%"></span></span>
      <span class="m-task-meta">${t.progress_percent}% · ${people}</span>
    </button>
    ${open ? `
    <div class="m-steps" role="group" aria-label="Où j'en suis">
      <div class="v-muted" style="margin-bottom:6px">Où en es-tu ?</div>
      ${M_STEPS.map(s => `<button type="button" class="m-step${s.value === t.progress_percent ? " active" : ""}${s.value === 100 ? " m-step--done" : ""}" data-id="${t.id}" data-value="${s.value}">${s.label}</button>`).join("")}
      ${mDriveOn ? `<button type="button" class="v-link-btn m-drive" data-id="${t.id}" style="margin-right:14px;margin-top:8px">📁 Documents</button>` : ""}
      <a class="v-link-btn" href="/suivi#task-${t.id}" style="display:inline-block;margin-top:8px">Voir la fiche complète →</a>
    </div>` : ""}
  </div>`;
}

function mSection(title, tasks, emptyText) {
  if (!tasks.length && !emptyText) return "";
  return `<div class="v-section">${title}${tasks.length ? ` <span class="v-muted">(${tasks.length})</span>` : ""}</div>` +
    (tasks.length ? tasks.map(mCard).join("") : `<div class="v-card v-muted">${emptyText}</div>`);
}

function mRender() {
  const today = new Date(mToday + "T00:00:00");
  const horizon = new Date(today.getTime() + 31 * 86400000);
  let list = mTasks.filter(t => !t.is_milestone || true);
  if (mScope === "mine") list = list.filter(mIsMine);
  const dated = list.filter(t => t.start_date && t.end_date);
  const doing = dated.filter(t => t.status === "in_progress" && t.display_status !== "late");
  const finalise = dated.filter(t => t.display_status === "late");
  const soon = dated.filter(t => {
    if (t.status !== "todo" || t.display_status === "late") return false;
    const start = new Date(t.start_date + "T00:00:00");
    return start >= today && start <= horizon;
  }).sort((a, b) => a.start_date.localeCompare(b.start_date));
  const done = list.filter(t => t.status === "done");
  doing.sort((a, b) => a.end_date.localeCompare(b.end_date));
  finalise.sort((a, b) => a.end_date.localeCompare(b.end_date));

  let html = "";
  html += mSection("En cours", doing, "");
  html += mSection("À finaliser quand tu peux", finalise, "");
  html += mSection("Bientôt", soon, doing.length || finalise.length ? "" : "Rien de prévu dans les prochaines semaines. Profites-en !");
  if (done.length) {
    html += `<div class="v-card m-done">🎉 ${done.length} tâche${done.length > 1 ? "s" : ""} déjà terminée${done.length > 1 ? "s" : ""}. Bravo !</div>`;
  }
  if (!html) html = `<div class="v-card" style="text-align:center"><span class="v-chip v-chip--ok">Tout est calme</span><div class="v-line" style="margin-top:10px">${mScope === "mine" ? "Tu n'as pas de tâche en ce moment." : "Rien à signaler dans l'équipe."} Merci pour ton aide !</div></div>`;
  document.getElementById("m-tasks").innerHTML = html;
}

async function mLoad() {
  try {
    const data = await apiFetch("/api/gantt-data");
    mTasks = data.tasks; mCategories = data.categories; mToday = data.today;
    mRender();
  } catch (e) {
    document.getElementById("m-tasks").innerHTML = '<div class="v-card v-muted">Impossible de charger les tâches pour le moment. Réessaie dans un instant.</div>';
  }
}

async function mSetProgress(id, value) {
  const status = value === 0 ? "todo" : value === 100 ? "done" : "in_progress";
  try {
    await apiFetch(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify({ progress_percent: value, status }) });
    showToast(value === 100 ? "Bravo, une de plus de terminée !" : "Merci, c'est noté !");
    mOpenId = null;
    await apiFetch("/api/drive/status").then(d => { mDriveOn = !!d.enabled; mRender(); }).catch(() => {});
mLoad();
  } catch (e) {
    showToast("Ça n'a pas pris. Réessaie dans un instant.");
  }
}

document.addEventListener("click", (e) => {
  const seg = e.target.closest(".v-seg-btn");
  if (seg) {
    mScope = seg.dataset.scope;
    document.querySelectorAll(".v-seg-btn").forEach(b => b.classList.toggle("active", b === seg));
    mOpenId = null; mRender(); return;
  }
  const drv = e.target.closest(".m-drive");
  if (drv) {
    drv.textContent = "📁 Un instant…";
    apiFetch(`/api/tasks/${drv.dataset.id}/drive`).then(d => {
      if (d.folder_url) location.href = d.folder_url;
      else { drv.textContent = "📁 Documents"; showToast(d.error || "Le Drive n'est pas disponible."); }
    }).catch(() => { drv.textContent = "📁 Documents"; showToast("Le Drive ne répond pas pour le moment."); });
    return;
  }
  const step = e.target.closest(".m-step");
  if (step) { mSetProgress(parseInt(step.dataset.id), parseInt(step.dataset.value)); return; }
  const head = e.target.closest(".m-task-head");
  if (head) { const id = parseInt(head.dataset.id); mOpenId = mOpenId === id ? null : id; mRender(); }
});

apiFetch("/api/drive/status").then(d => { mDriveOn = !!d.enabled; mRender(); }).catch(() => {});
mLoad();
