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

function suiviRow(t) {
  const cat = suivi_data.categories.find(c => c.id === t.category_id);
  const tr = document.createElement("tr");
  tr.style.cursor = "pointer";
  tr.onclick = () => openTaskModal(t.id);
  tr.innerHTML = `
    <td>${t.name}</td>
    <td class="muted">${cat ? cat.name : ""}</td>
    <td>${t.start_date || ""} → ${t.end_date || ""}</td>
    <td>${t.progress_percent}%</td>
    <td>${t.responsibles.map(r => r.name).join(", ") || '<span class="muted">Non attribuée</span>'}</td>
    <td><span class="badge ${t.display_status}">${SUIVI_STATUS_LABELS[t.display_status]}</span></td>
  `;
  return tr;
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

  fillTable("suivi-late", late, "Aucune tâche en retard.");
  fillTable("suivi-in-progress", inProgress, "Aucune tâche en cours.");
  fillTable("suivi-upcoming", upcoming, "Aucune tâche à venir sur cette période.");
}

function fillTable(id, tasks, emptyMessage) {
  const tbody = document.getElementById(id);
  tbody.innerHTML = "";
  if (tasks.length === 0) {
    tbody.innerHTML = `<tr><td class="muted">${emptyMessage}</td></tr>`;
    return;
  }
  for (const t of tasks) tbody.appendChild(suiviRow(t));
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
