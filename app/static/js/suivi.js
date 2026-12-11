let suivi_data = null;
let suivi_filters = { responsible: "", horizon: "1", horizonDate: null };

const SUIVI_STATUS_LABELS = { todo: "À faire", in_progress: "En cours", done: "Terminé", late: "En retard" };

async function loadSuiviData() {
  suivi_data = await apiFetch("/api/gantt-data");
  window.TODAY_ISO = suivi_data.today;
  window.CURRENT_PROJECT_ID = suivi_data.project.id;
  initTaskModal(suivi_data.tasks, suivi_data.categories, loadSuiviData);
  renderSuivi();
  openTaskFromHash();
}

function openTaskFromHash() {
  const match = window.location.hash.match(/^#task-(\d+)$/);
  if (match) {
    const taskId = parseInt(match[1]);
    if (suivi_data.tasks.some(t => t.id === taskId)) openTaskModal(taskId);
  }
}

function suiviTaskMatchesResponsible(t) {
  if (suivi_filters.responsible === "unassigned") return t.responsibles.length === 0;
  if (suivi_filters.responsible.startsWith("user:")) {
    const uid = parseInt(suivi_filters.responsible.split(":")[1]);
    return t.responsibles.some(r => r.user_id === uid);
  }
  return true;
}

function suiviEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function suiviDate(iso) {
  if (!iso) return "";
  const d = new Date(iso + "T00:00:00");
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString("fr-BE", sameYear ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" });
}

function suiviRow(t) {
  const cat = suivi_data.categories.find(c => c.id === t.category_id);
  const row = document.createElement("div");
  row.className = "task-row";
  row.tabIndex = 0;
  row.onclick = () => openTaskModal(t.id);
  row.onkeydown = (e) => { if (e.key === "Enter") openTaskModal(t.id); };
  let lateNote = "";
  if (t.display_status === "late" && t.end_date) {
    const days = Math.round((new Date(suivi_data.today + "T00:00:00") - new Date(t.end_date + "T00:00:00")) / 86400000);
    if (days > 0) lateNote = `<span class="late-note">en retard de ${days} jour${days > 1 ? "s" : ""}</span>`;
  }
  const people = t.responsibles.map(r => suiviEsc(r.name)).join(", ");
  row.innerHTML = `
    <div class="task-main">
      <div class="task-name">${suiviEsc(t.name)}</div>
      <div class="task-meta">${cat ? suiviEsc(cat.name) + " · " : ""}${suiviDate(t.start_date)} → ${suiviDate(t.end_date)} ${lateNote}</div>
    </div>
    <div class="task-side">
      <div class="task-progress" title="${t.progress_percent}%"><div style="width:${t.progress_percent}%"></div></div>
      <span class="task-percent">${t.progress_percent}%</span>
      <span class="task-people">${people || '<span class="muted">Non attribuée</span>'}</span>
      <span class="badge ${t.display_status}">${SUIVI_STATUS_LABELS[t.display_status]}</span>
    </div>`;
  return row;
}

function renderSuivi() {
  const today = new Date(suivi_data.today + "T00:00:00");
  const horizonDate = suivi_filters.horizonDate
    ? new Date(suivi_filters.horizonDate + "T00:00:00")
    : new Date(today.getTime() + parseInt(suivi_filters.horizon) * 31 * 86400000);

  const datedTasks = suivi_data.tasks.filter(t => t.start_date && t.end_date);
  const filtered = datedTasks.filter(suiviTaskMatchesResponsible);

  const late = filtered.filter(t => t.display_status === "late");
  const inProgress = filtered.filter(t => t.status === "in_progress" && t.display_status !== "late");
  const upcoming = filtered.filter(t => {
    if (t.status !== "todo" || t.display_status === "late") return false;
    if (!t.start_date) return false;
    const start = new Date(t.start_date + "T00:00:00");
    return start >= today && start <= horizonDate;
  });

  late.sort((a, b) => (a.end_date || "").localeCompare(b.end_date || ""));
  inProgress.sort((a, b) => (a.end_date || "").localeCompare(b.end_date || ""));
  upcoming.sort((a, b) => (a.start_date || "").localeCompare(b.start_date || ""));

  fillTable("suivi-late", late, "Rien en retard, bravo ✅");
  fillTable("suivi-in-progress", inProgress, "Aucune tâche en cours.");
  fillTable("suivi-upcoming", upcoming, "Aucune tâche à venir sur cette période.");
  document.getElementById("count-late").textContent = late.length ? `(${late.length})` : "";
  document.getElementById("count-in-progress").textContent = inProgress.length ? `(${inProgress.length})` : "";
  document.getElementById("count-upcoming").textContent = upcoming.length ? `(${upcoming.length})` : "";
}

function fillTable(id, tasks, emptyMessage) {
  const box = document.getElementById(id);
  box.innerHTML = "";
  if (tasks.length === 0) {
    box.innerHTML = `<div class="task-empty">${emptyMessage}</div>`;
    return;
  }
  for (const t of tasks) box.appendChild(suiviRow(t));
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll('.pill-filter[data-filter-type="responsible"]').forEach(pill => {
    pill.addEventListener("click", () => {
      document.querySelectorAll('.pill-filter[data-filter-type="responsible"]').forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      suivi_filters.responsible = pill.dataset.value;
      renderSuivi();
    });
  });
  document.querySelectorAll('.pill-filter[data-filter-type="horizon"]').forEach(pill => {
    pill.addEventListener("click", () => {
      document.querySelectorAll('.pill-filter[data-filter-type="horizon"]').forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      suivi_filters.horizon = pill.dataset.value;
      suivi_filters.horizonDate = null;
      document.getElementById("horizon-date-picker").value = "";
      renderSuivi();
    });
  });
  document.getElementById("horizon-date-picker").addEventListener("change", (e) => {
    if (!e.target.value) return;
    document.querySelectorAll('.pill-filter[data-filter-type="horizon"]').forEach(p => p.classList.remove("active"));
    suivi_filters.horizonDate = e.target.value;
    renderSuivi();
  });
  loadSuiviData();
});
