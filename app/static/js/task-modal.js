// Module partagé du panneau de détail/édition d'une tâche.
// Utilisé par la page Gantt ET par l'onglet "Suivi des tâches" (même
// panneau, mêmes données, voir cahier des charges section 3bis).

let _tmTasks = [];
let _tmCategories = [];
let _tmReload = async () => {};
let currentTaskId = null;
let creatingTaskContext = null;
let pendingConfirmAction = null;

function initTaskModal(tasks, categories, reloadFn) {
  _tmTasks = tasks;
  _tmCategories = categories;
  _tmReload = reloadFn;
  _tmConnectChatSocket();
}

function tmTaskById(id) { return _tmTasks.find(t => t.id === id); }

// Numérotation "chapitre" (1, 1.1, 1.2, 1.1.1...) des catégories/tâches,
// dans le même ordre d'affichage que le Gantt (order_index, hiérarchie
// catégorie > tâche > sous-tâches). Recalculée à chaque rechargement des
// données puisqu'elle dépend de l'ordre courant.
function computeTaskNumbering() {
  const catNumbers = new Map();
  const taskNumbers = new Map();
  const childrenByParent = {};
  for (const t of _tmTasks) {
    const key = t.parent_task_id || ("cat:" + t.category_id);
    (childrenByParent[key] = childrenByParent[key] || []).push(t);
  }
  for (const key in childrenByParent) childrenByParent[key].sort((a, b) => a.order_index - b.order_index);

  function numberChildren(parentKey, prefix) {
    const children = childrenByParent[parentKey] || [];
    children.forEach((t, i) => {
      const num = `${prefix}.${i + 1}`;
      taskNumbers.set(t.id, num);
      numberChildren(t.id, num);
    });
  }

  _tmCategories.slice().sort((a, b) => a.order_index - b.order_index).forEach((cat, i) => {
    const num = String(i + 1);
    catNumbers.set(cat.id, num);
    numberChildren("cat:" + cat.id, num);
  });

  return { catNumbers, taskNumbers };
}

const DURATION_UNIT_TO_DAYS = { hour: 1 / 24, day: 1, week: 7, month: 30 };

function daysToUnitValue(days, unit) {
  const factor = DURATION_UNIT_TO_DAYS[unit] || 1;
  return Math.round((days / factor) * 100) / 100;
}
function unitValueToDays(value, unit) {
  const factor = DURATION_UNIT_TO_DAYS[unit] || 1;
  return value * factor;
}

// ---- Délai (lag/anchor) en jours ou en mois, plus lisible pour les
// longues durées (ex: "-181 jours" -> "-6 mois avant le Jour J") ----
function defaultLagUnit(days) {
  return Math.abs(days) >= 60 ? "month" : "day";
}

// lag_days / anchor_offset_days sont des entiers en base : on arrondit
// après conversion depuis l'unité affichée (jours ou mois).
function lagUnitValueToDays(value, unit) {
  return Math.round(unitValueToDays(value, unit));
}

function lagUnitSelectHtml(targetId, selectedUnit) {
  return `<select class="dep-lag-unit" data-target="${targetId}" style="flex:1">
    <option value="day" ${selectedUnit === "day" ? "selected" : ""}>jour(s)</option>
    <option value="month" ${selectedUnit === "month" ? "selected" : ""}>mois</option>
  </select>`;
}

function jourJLabelText(days) {
  return days >= 0 ? "📍 Commence après le Jour J de" : "📍 Termine avant le Jour J de";
}

function updateJourJLabel() {
  const input = document.getElementById("dep-lag-jourj");
  const label = document.getElementById("dep-jourj-label");
  if (!input || !label) return;
  const unit = input.dataset.lastunit || "day";
  const days = unitValueToDays(parseFloat(input.value) || 0, unit);
  label.textContent = jourJLabelText(days);
}

document.addEventListener("change", (e) => {
  if (!e.target.classList.contains("dep-lag-unit")) return;
  const input = document.getElementById(e.target.dataset.target);
  if (!input) return;
  const prevUnit = input.dataset.lastunit || "day";
  const days = unitValueToDays(parseFloat(input.value) || 0, prevUnit);
  input.value = daysToUnitValue(days, e.target.value);
  input.dataset.lastunit = e.target.value;
  if (e.target.dataset.target === "dep-lag-jourj") updateJourJLabel();
});

function populateSelects() {
  const catSelect = document.getElementById("tf-category");
  catSelect.innerHTML = _tmCategories.map(c => `<option value="${c.id}">${c.name}</option>`).join("");

  const depSelect = document.getElementById("tf-dep-select");
  const numbering = computeTaskNumbering();
  const sortedTasks = _tmTasks.filter(t => t.id !== currentTaskId).slice().sort((a, b) => {
    const na = numbering.taskNumbers.get(a.id) || "";
    const nb = numbering.taskNumbers.get(b.id) || "";
    return na.localeCompare(nb, undefined, { numeric: true });
  });
  depSelect.innerHTML = '<option value="">Aucune (dates fixes)</option><option value="jourj">📍 Jour J</option>' +
    sortedTasks.map(t => {
      const num = numbering.taskNumbers.get(t.id);
      return `<option value="${t.id}">${num ? num + " " : ""}${t.name}</option>`;
    }).join("");
  document.getElementById("tf-dep-lag").value = 0;
  document.getElementById("tf-dep-lag-unit").value = "day";

  document.getElementById("tf-assign-search").value = "";
  _tmSelectedAssignValue = null;
  setupAssignAutocomplete();

  const respDiv = document.getElementById("tf-responsibles");
  respDiv.innerHTML = (window.CURRENT_USERS || []).map(u => `
    <label class="flex"><input type="checkbox" class="tf-resp-checkbox" value="${u.id}" style="width:auto"> ${u.name}</label>
  `).join("");
}

function openNewTaskModal(context) {
  creatingTaskContext = context;
  currentTaskId = null;
  populateSelects();
  document.getElementById("task-modal-title").textContent = "Nouvelle tâche";
  document.getElementById("tf-add-subtask-btn").classList.add("hidden");
  document.getElementById("tf-name").value = "";
  document.getElementById("tf-category").value = context.category_id || "";
  document.getElementById("tf-duration").value = 1;
  document.getElementById("tf-duration-unit").value = "day";
  _lastDurationUnit = "day";
  document.getElementById("tf-milestone").checked = false;
  document.getElementById("tf-dep-select").value = "";
  document.getElementById("tf-dep-lag").value = 0;
  document.getElementById("tf-dep-lag-unit").value = "day";
  document.getElementById("tf-start-date").disabled = false;
  document.getElementById("tf-start-date").value = window.TODAY_ISO || "";
  document.getElementById("tf-end-date").value = "";
  document.getElementById("tf-start-time").value = "";
  document.getElementById("tf-end-time").value = "";
  document.getElementById("tf-progress").value = 0;
  document.getElementById("tf-progress-val").textContent = "0%";
  document.getElementById("tf-status").value = "todo";
  document.getElementById("tf-dependencies-list").innerHTML = "";
  document.getElementById("tf-assignments-list").innerHTML = "";
  document.getElementById("tf-cost-estimated").value = "";
  document.getElementById("tf-cost-actual").value = "";
  document.getElementById("tf-revenue-estimated").value = "";
  document.getElementById("tf-revenue-actual").value = "";
  document.getElementById("task-modal-overlay").classList.remove("hidden");
  _tmSetChatEnabled(false);
  document.getElementById("tf-drive-section").classList.add("hidden");
  document.getElementById("tf-summary").textContent = "";
  tmResetState(true);
}

// Documents du dossier Drive de la tâche (section masquée si le Drive n'est pas branché)
async function loadTaskDrive(taskId) {
  const section = document.getElementById("tf-drive-section");
  section.classList.add("hidden");
  let d;
  try { d = await apiFetch(`/api/tasks/${taskId}/drive`); } catch (e) { return; }
  if (taskId !== currentTaskId || !d.enabled) return;
  section.classList.remove("hidden");
  const box = document.getElementById("tf-drive-files");
  const link = document.getElementById("tf-drive-open");
  if (d.error) { link.classList.add("hidden"); box.textContent = d.error; return; }
  link.classList.remove("hidden");
  link.href = d.folder_url;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  box.innerHTML = d.files.length
    ? d.files.map(f => `<div>${f.is_folder ? "📁" : "📄"} <a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.name)}</a></div>`).join("")
    : "Le dossier est prêt et encore vide. Les documents déposés dans le Drive apparaîtront ici.";
}

function openTaskModal(taskId) {
  currentTaskId = taskId;
  creatingTaskContext = null;
  const t = tmTaskById(taskId);
  populateSelects();
  document.getElementById("task-modal-title").textContent = t.name;
  document.getElementById("tf-add-subtask-btn").classList.remove("hidden");
  document.getElementById("tf-name").value = t.name;
  document.getElementById("tf-category").value = t.category_id || "";
  document.getElementById("tf-duration-unit").value = t.duration_unit || "day";
  document.getElementById("tf-duration").value = daysToUnitValue(t.duration_days, t.duration_unit || "day");
  _lastDurationUnit = t.duration_unit || "day";
  document.getElementById("tf-milestone").checked = t.is_milestone;

  const hasAnyDependency = !!t.anchor || t.dependencies.length > 0;
  document.getElementById("tf-start-date").disabled = hasAnyDependency;
  document.getElementById("tf-start-date").value = t.start_date || "";
  document.getElementById("tf-end-date").value = t.end_date || "";
  document.getElementById("tf-start-time").value = t.start_time || "";
  document.getElementById("tf-end-time").value = t.end_time || "";
  document.getElementById("tf-progress").value = t.progress_percent;
  document.getElementById("tf-progress-val").textContent = t.progress_percent + "%";
  document.getElementById("tf-status").value = t.status;
  document.getElementById("tf-cost-estimated").value = t.cost_estimated ?? "";
  document.getElementById("tf-cost-actual").value = t.cost_actual ?? "";
  document.getElementById("tf-revenue-estimated").value = t.revenue_estimated ?? "";
  document.getElementById("tf-revenue-actual").value = t.revenue_actual ?? "";

  document.querySelectorAll(".tf-resp-checkbox").forEach(cb => {
    cb.checked = t.responsibles.some(r => r.user_id === parseInt(cb.value));
  });

  const numbering = computeTaskNumbering();
  let depsHtml = "";
  if (t.anchor) {
    const jourJLag = t.anchor === "after_j" ? t.anchor_offset_days : -t.anchor_offset_days;
    const unit = defaultLagUnit(jourJLag);
    depsHtml += `<div class="flex between mt" style="align-items:center">
      <span style="flex:2" id="dep-jourj-label">${jourJLabelText(jourJLag)}</span>
      <input type="number" step="0.5" value="${daysToUnitValue(jourJLag, unit)}" style="flex:1" id="dep-lag-jourj"
             data-lastunit="${unit}" oninput="updateJourJLabel()" title="délai (- possible)">
      ${lagUnitSelectHtml("dep-lag-jourj", unit)}
      <button type="button" class="secondary" onclick="saveDependencyLag(${taskId}, 'jourj')">✓</button>
      <button type="button" class="secondary" onclick="removeDependency(${taskId}, 'jourj')">✕</button>
    </div>`;
  }
  depsHtml += t.dependencies.map(d => {
    const pred = tmTaskById(d.depends_on_task_id);
    const num = pred ? numbering.taskNumbers.get(pred.id) : null;
    const label = pred ? `${num ? num + " " : ""}${pred.name}` : "?";
    const unit = defaultLagUnit(d.lag_days);
    return `<div class="flex between mt" style="align-items:center">
      <span style="flex:2">${label}</span>
      <input type="number" step="0.5" value="${daysToUnitValue(d.lag_days, unit)}" style="flex:1" id="dep-lag-${d.id}"
             data-lastunit="${unit}" title="délai (- possible)">
      ${lagUnitSelectHtml("dep-lag-" + d.id, unit)}
      <button type="button" class="secondary" onclick="saveDependencyLag(${taskId}, ${d.id})">✓</button>
      <button type="button" class="secondary" onclick="removeDependency(${taskId}, ${d.id})">✕</button>
    </div>`;
  }).join("");
  document.getElementById("tf-dependencies-list").innerHTML = depsHtml || '<p class="muted">Aucune</p>';

  document.getElementById("tf-assignments-list").innerHTML = t.assignments.map(a => `
    <div class="flex between mt">
      <span>${a.name}</span>
      <select onchange="updateAssignmentStatus(${a.id}, this.value)">
        <option value="to_confirm" ${a.availability_status === "to_confirm" ? "selected" : ""}>À confirmer</option>
        <option value="confirmed" ${a.availability_status === "confirmed" ? "selected" : ""}>Confirmé</option>
        <option value="unavailable" ${a.availability_status === "unavailable" ? "selected" : ""}>Indisponible</option>
      </select>
      <button type="button" class="secondary" onclick="removeAssignment(${a.id})">✕</button>
    </div>`).join("") || '<p class="muted">Aucune</p>';

  document.getElementById("task-modal-overlay").classList.remove("hidden");
  _tmSetChatEnabled(true);
  loadTaskChatMessages(taskId);
  loadTaskDrive(taskId);
  document.getElementById("tf-summary").textContent = tmSummary(t);
  tmResetState(false);
}

// ---- Fenêtre en deux onglets : Suivi (au quotidien) et Réglages (une fois) ----

function setTaskTab(tab) {
  document.getElementById("tm-panel-suivi").classList.toggle("hidden", tab !== "suivi");
  document.getElementById("tm-panel-reglages").classList.toggle("hidden", tab !== "reglages");
  document.getElementById("tm-tab-suivi").classList.toggle("active", tab === "suivi");
  document.getElementById("tm-tab-reglages").classList.toggle("active", tab === "reglages");
}

// « Enregistrer » n'apparaît que s'il y a quelque chose à enregistrer.
function tmMarkDirty() {
  document.getElementById("tf-save-btn").classList.remove("hidden");
}

function tmResetState(isNew) {
  setTaskTab(isNew ? "reglages" : "suivi");
  document.getElementById("tf-save-btn").classList.toggle("hidden", !isNew);
  document.querySelector("#task-modal-overlay details.more-menu").removeAttribute("open");
  document.querySelector("#task-modal-overlay details.more-menu").classList.toggle("hidden", isNew);
  tmSyncStatus();
}

function tmSyncStatus() {
  const v = document.getElementById("tf-status").value;
  document.querySelectorAll("#tf-status-btns button").forEach(b => b.classList.toggle("active", b.dataset.status === v));
}

function setTaskStatus(status) {
  document.getElementById("tf-status").value = status;
  if (status === "done") {
    document.getElementById("tf-progress").value = 100;
    document.getElementById("tf-progress-val").textContent = "100%";
  }
  tmSyncStatus();
  tmMarkDirty();
}

function tmSummary(t) {
  const fmt = (iso) => iso ? new Date(iso + "T00:00:00").toLocaleDateString("fr-BE", { day: "numeric", month: "long" }) : "";
  const cat = (_tmCategories || []).find(c => c.id === t.category_id);
  const dates = t.start_date ? (t.end_date && t.end_date !== t.start_date ? `${fmt(t.start_date)} → ${fmt(t.end_date)}` : fmt(t.start_date)) : "";
  return [cat ? cat.name : "", dates].filter(Boolean).join(" · ");
}

const _TM_DIRTY_IDS = new Set(["tf-name", "tf-category", "tf-duration", "tf-duration-unit", "tf-milestone", "tf-start-date",
  "tf-start-time", "tf-end-time", "tf-progress", "tf-cost-estimated", "tf-cost-actual", "tf-revenue-estimated", "tf-revenue-actual"]);
["input", "change"].forEach(evt => document.addEventListener(evt, (e) => {
  if (!e.target.closest || !e.target.closest("#task-modal-overlay")) return;
  if (_TM_DIRTY_IDS.has(e.target.id) || e.target.classList.contains("tf-resp-checkbox")) tmMarkDirty();
}));

function closeTaskModal() {
  document.getElementById("task-modal-overlay").classList.add("hidden");
}

// Créer une sous-tâche directement depuis la fiche de la tâche courante
// (en plus du "+" déjà présent sur chaque ligne du Gantt).
function addSubtaskFromModal() {
  if (!currentTaskId) return;
  const t = tmTaskById(currentTaskId);
  openNewTaskModal({ category_id: t.category_id, parent_task_id: t.id });
}
let _lastDurationUnit = "day";
document.addEventListener("change", (e) => {
  if (e.target.id === "tf-progress") document.getElementById("tf-progress-val").textContent = e.target.value + "%";
  if (e.target.id === "tf-duration-unit") {
    const durInput = document.getElementById("tf-duration");
    const currentDays = unitValueToDays(parseFloat(durInput.value) || 0, _lastDurationUnit);
    durInput.value = daysToUnitValue(currentDays, e.target.value);
    _lastDurationUnit = e.target.value;
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id === "tf-progress") document.getElementById("tf-progress-val").textContent = e.target.value + "%";
});

function numOrNull(id) {
  const v = document.getElementById(id).value;
  return v === "" ? null : parseFloat(v);
}

async function saveTask() {
  const responsibleIds = Array.from(document.querySelectorAll(".tf-resp-checkbox:checked")).map(cb => parseInt(cb.value));

  const durationUnit = document.getElementById("tf-duration-unit").value;
  const durationValue = parseFloat(document.getElementById("tf-duration").value) || 1;

  const payload = {
    name: document.getElementById("tf-name").value,
    category_id: document.getElementById("tf-category").value ? parseInt(document.getElementById("tf-category").value) : null,
    duration_days: unitValueToDays(durationValue, durationUnit),
    duration_unit: durationUnit,
    is_milestone: document.getElementById("tf-milestone").checked,
    start_time: document.getElementById("tf-start-time").value || null,
    end_time: document.getElementById("tf-end-time").value || null,
    progress_percent: parseInt(document.getElementById("tf-progress").value),
    status: document.getElementById("tf-status").value,
    cost_estimated: numOrNull("tf-cost-estimated"),
    cost_actual: numOrNull("tf-cost-actual"),
    revenue_estimated: numOrNull("tf-revenue-estimated"),
    revenue_actual: numOrNull("tf-revenue-actual"),
    responsible_user_ids: responsibleIds,
  };

  if (currentTaskId) {
    // La dépendance (tâche précédente ou Jour J) se gère exclusivement via
    // la section Dépendances (Ajouter/✓/✕) : on ne touche ici aux dates
    // que si la tâche est indépendante (aucune dépendance, aucun ancrage).
    const t = tmTaskById(currentTaskId);
    const hasAnyDependency = !!t.anchor || t.dependencies.length > 0;
    if (!hasAnyDependency) {
      payload.start_date = document.getElementById("tf-start-date").value;
      payload.clear_dates = false;
    }
    const res = await apiFetch(`/api/tasks/${currentTaskId}`, { method: "PATCH", body: JSON.stringify(payload) });
    if (res.requires_confirmation) {
      closeTaskModal();
      showDominoModal(res.diff, async () => {
        await apiFetch(`/api/tasks/${currentTaskId}?confirm=true`, { method: "PATCH", body: JSON.stringify(payload) });
        await _tmReload();
      });
      return;
    }
  } else {
    payload.parent_task_id = creatingTaskContext.parent_task_id;
    if (creatingTaskContext.category_id) payload.category_id = creatingTaskContext.category_id;
    // À la création, choisir "Jour J" dans le menu des dépendances ancre
    // directement la tâche (équivalent de l'ancien choix radio avant/après
    // J). Une vraie tâche précédente ne peut être liée qu'après la
    // création (cf. section Dépendances), comme avant cette fusion.
    const depValue = document.getElementById("tf-dep-select").value;
    if (depValue === "jourj") {
      const lagUnit = document.getElementById("tf-dep-lag-unit").value;
      const lagValue = parseFloat(document.getElementById("tf-dep-lag").value) || 0;
      const lag = lagUnitValueToDays(lagValue, lagUnit);
      payload.anchor = lag >= 0 ? "after_j" : "before_j";
      payload.anchor_offset_days = Math.abs(lag);
    } else {
      payload.start_date = document.getElementById("tf-start-date").value;
    }
    await apiFetch("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
  }
  closeTaskModal();
  await _tmReload();
}

async function deleteCurrentTask() {
  if (!currentTaskId) return;
  document.querySelector("#task-modal-overlay details.more-menu").removeAttribute("open");
  if (!confirm("Mettre cette tâche (et ses sous-tâches) dans les Archives ? Tu pourras la restaurer à tout moment.")) return;
  await apiFetch(`/api/tasks/${currentTaskId}`, { method: "DELETE" });
  closeTaskModal();
  await _tmReload();
}

async function addDependency() {
  const depValue = document.getElementById("tf-dep-select").value;
  const lagUnit = document.getElementById("tf-dep-lag-unit").value;
  const lagValue = parseFloat(document.getElementById("tf-dep-lag").value) || 0;
  const lag = lagUnitValueToDays(lagValue, lagUnit);
  if (!currentTaskId || !depValue) return;
  if (depValue === "jourj") { await applyJourJAnchor(currentTaskId, lag); return; }
  const depId = parseInt(depValue);
  const res = await apiFetch(`/api/tasks/${currentTaskId}/dependencies`, { method: "POST", body: JSON.stringify({ depends_on_task_id: depId, lag_days: lag }) });
  if (res.requires_confirmation) {
    closeTaskModal();
    showDominoModal(res.diff, async () => {
      await apiFetch(`/api/tasks/${currentTaskId}/dependencies?confirm=true`, { method: "POST", body: JSON.stringify({ depends_on_task_id: depId, lag_days: lag }) });
      await _tmReload();
    });
    return;
  }
  await _tmReload();
  openTaskModal(currentTaskId);
}

// "Jour J" choisi comme dépendance : équivaut à un ancrage (anchor +
// anchor_offset_days), positif = après J, négatif = avant J, cohérent
// avec la convention lag positif/négatif déjà utilisée pour les
// dépendances entre tâches.
async function applyJourJAnchor(taskId, lag) {
  const anchor = lag >= 0 ? "after_j" : "before_j";
  const body = JSON.stringify({ anchor, anchor_offset_days: Math.abs(lag), clear_dates: true });
  const res = await apiFetch(`/api/tasks/${taskId}`, { method: "PATCH", body });
  if (res.requires_confirmation) {
    closeTaskModal();
    showDominoModal(res.diff, async () => {
      await apiFetch(`/api/tasks/${taskId}?confirm=true`, { method: "PATCH", body });
      await _tmReload();
    });
    return;
  }
  await _tmReload();
  openTaskModal(taskId);
}

async function saveDependencyLag(taskId, dependencyId) {
  if (dependencyId === "jourj") {
    const input = document.getElementById("dep-lag-jourj");
    const lag = lagUnitValueToDays(parseFloat(input.value) || 0, input.dataset.lastunit || "day");
    await applyJourJAnchor(taskId, lag);
    return;
  }
  const input = document.getElementById(`dep-lag-${dependencyId}`);
  const lag = lagUnitValueToDays(parseFloat(input.value) || 0, input.dataset.lastunit || "day");
  const dep = tmTaskById(taskId).dependencies.find(d => d.id === dependencyId);
  const body = JSON.stringify({ depends_on_task_id: dep.depends_on_task_id, lag_days: lag });
  const res = await apiFetch(`/api/tasks/${taskId}/dependencies/${dependencyId}`, { method: "PATCH", body });
  if (res.requires_confirmation) {
    closeTaskModal();
    showDominoModal(res.diff, async () => {
      await apiFetch(`/api/tasks/${taskId}/dependencies/${dependencyId}?confirm=true`, { method: "PATCH", body });
      await _tmReload();
    });
    return;
  }
  await _tmReload();
  openTaskModal(taskId);
}

async function removeDependency(taskId, dependencyId) {
  if (dependencyId === "jourj") {
    const t = tmTaskById(taskId);
    const body = JSON.stringify({ anchor: null, start_date: t.start_date, clear_dates: false });
    const res = await apiFetch(`/api/tasks/${taskId}`, { method: "PATCH", body });
    if (res.requires_confirmation) {
      closeTaskModal();
      showDominoModal(res.diff, async () => {
        await apiFetch(`/api/tasks/${taskId}?confirm=true`, { method: "PATCH", body });
        await _tmReload();
      });
      return;
    }
    await _tmReload();
    openTaskModal(taskId);
    return;
  }
  await apiFetch(`/api/tasks/${taskId}/dependencies/${dependencyId}`, { method: "DELETE" });
  await _tmReload();
  openTaskModal(taskId);
}

let _tmSelectedAssignValue = null;

function _tmAssignCandidates() {
  const users = (window.CURRENT_USERS || []).map(u => ({ value: `user:${u.id}`, name: u.name, label: `${u.name} (organisateur)` }));
  const volunteers = (window.CURRENT_VOLUNTEERS || []).map(v => ({ value: `volunteer:${v.id}`, name: v.name, label: `${v.name} (bénévole)` }));
  return [...users, ...volunteers];
}

function setupAssignAutocomplete() {
  const input = document.getElementById("tf-assign-search");
  const box = document.getElementById("tf-assign-suggestions");
  if (input.dataset.bound) return;
  input.dataset.bound = "1";

  input.addEventListener("input", () => {
    _tmSelectedAssignValue = null;
    const query = input.value.trim().toLowerCase();
    if (!query) { box.classList.add("hidden"); return; }
    const matches = _tmAssignCandidates().filter(c => c.name.toLowerCase().includes(query));
    if (matches.length === 0) { box.classList.add("hidden"); return; }
    box.innerHTML = matches.map(c => `
      <div class="mention-suggestion-item" style="padding:6px 10px;cursor:pointer;border-radius:4px"
           data-value="${c.value}" data-label="${c.label}">${c.label}</div>
    `).join("");
    box.querySelectorAll("[data-value]").forEach(el => {
      el.addEventListener("click", () => {
        _tmSelectedAssignValue = el.dataset.value;
        input.value = el.dataset.label;
        box.classList.add("hidden");
      });
    });
    box.classList.remove("hidden");
  });
  document.addEventListener("click", (e) => {
    if (e.target.id !== "tf-assign-search") box.classList.add("hidden");
  });
}

async function addAssignment() {
  if (!_tmSelectedAssignValue || !currentTaskId) {
    showToast("Sélectionnez une personne dans la liste de suggestions.");
    return;
  }
  const [kind, id] = _tmSelectedAssignValue.split(":");
  const payload = kind === "user" ? { user_id: parseInt(id) } : { volunteer_id: parseInt(id) };
  await apiFetch(`/api/tasks/${currentTaskId}/assignments`, { method: "POST", body: JSON.stringify(payload) });
  _tmSelectedAssignValue = null;
  await _tmReload();
  openTaskModal(currentTaskId);
}

async function updateAssignmentStatus(assignmentId, status) {
  await apiFetch(`/api/assignments/${assignmentId}`, { method: "PATCH", body: JSON.stringify({ availability_status: status }) });
  await _tmReload();
  if (currentTaskId) openTaskModal(currentTaskId);
}

async function removeAssignment(assignmentId) {
  await apiFetch(`/api/assignments/${assignmentId}`, { method: "DELETE" });
  await _tmReload();
  if (currentTaskId) openTaskModal(currentTaskId);
}

// ---- Chat de la tâche, intégré directement dans la fenêtre de détail ----
let _tmChatSocket = null;
let _tmChatConnected = false;

function _tmWsProtocol() { return window.location.protocol === "https:" ? "wss:" : "ws:"; }

function _tmConnectChatSocket() {
  if (_tmChatConnected || !window.CURRENT_PROJECT_ID) return;
  _tmChatConnected = true;
  _tmChatSocket = new WebSocket(`${_tmWsProtocol()}//${window.location.host}/ws/chat/${window.CURRENT_PROJECT_ID}`);
  _tmChatSocket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "message" && currentTaskId && data.message.task_id === currentTaskId) {
      _tmAppendChatMessage(data.message);
    }
  };
  _tmChatSocket.onclose = () => {
    _tmChatConnected = false;
    setTimeout(_tmConnectChatSocket, 2000);
  };
}

function _tmSetChatEnabled(enabled) {
  document.getElementById("tf-chat-input").disabled = !enabled;
  document.getElementById("tf-open-chat-page-link").classList.toggle("hidden", !enabled);
  if (!enabled) document.getElementById("tf-mute").classList.add("hidden");
  if (!enabled) {
    document.getElementById("tf-chat-messages").innerHTML = '<p class="muted" style="font-size:12px">Enregistrez la tâche pour activer son chat.</p>';
  }
}

function _tmEscapeHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function _tmLinkifyMentions(text) {
  return text.replace(/@([A-Za-zÀ-ÿ]+)/g, '<strong style="color:var(--primary)">@$1</strong>');
}

// La fenêtre de tâche n'affiche que les derniers messages ; le fil complet est dans l'onglet Chat.
const TM_CHAT_SHOWN = 3;
let _tmChatTotal = 0;

function _tmUpdateChatLink() {
  const link = document.getElementById("tf-open-chat-page-link");
  if (link) link.textContent = _tmChatTotal > TM_CHAT_SHOWN ? `Voir tout le chat (${_tmChatTotal}) →` : "Ouvrir dans l'onglet Chat →";
}

function _tmAppendChatMessage(msg) {
  const container = document.getElementById("tf-chat-messages");
  const div = document.createElement("div");
  div.style.marginBottom = "10px";
  const isMe = msg.user_id === window.CURRENT_USER_ID;
  const time = new Date(msg.created_at).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  div.innerHTML = `
    <div style="font-size:12px;color:var(--text-muted)">${isMe ? "Vous" : _tmEscapeHtml(msg.author_name)} · ${time}</div>
    <div>${_tmLinkifyMentions(_tmEscapeHtml(msg.content))}</div>
  `;
  const empty = container.querySelector("p.muted");
  if (empty) empty.remove();
  container.appendChild(div);
  _tmChatTotal++;
  while (container.children.length > TM_CHAT_SHOWN) container.removeChild(container.firstChild);
  _tmUpdateChatLink();
  container.scrollTop = container.scrollHeight;
}

async function loadTaskChatMessages(taskId) {
  const container = document.getElementById("tf-chat-messages");
  container.innerHTML = "";
  _tmChatTotal = 0;
  bindMuteButton(document.getElementById("tf-mute"), taskId);
  const messages = await apiFetch(`/api/chat/messages?task_id=${taskId}`);
  for (const m of messages) _tmAppendChatMessage(m);
  if (!messages.length) container.innerHTML = '<p class="muted" style="font-size:12px;margin:0">Pas encore de message. Écris le premier !</p>';
  _tmUpdateChatLink();
}

function sendTaskChatMessage() {
  const input = document.getElementById("tf-chat-input");
  const content = input.value.trim();
  if (!content || !currentTaskId) return;
  if (!_tmChatSocket || _tmChatSocket.readyState !== WebSocket.OPEN) {
    showToast("Connexion au chat en cours, réessayez dans un instant.");
    return;
  }
  _tmChatSocket.send(JSON.stringify({ content, task_id: currentTaskId }));
  input.value = "";
}

document.addEventListener("DOMContentLoaded", () => {
  const input = document.getElementById("tf-chat-input");
  if (input) {
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); sendTaskChatMessage(); }
    });
  }
  const link = document.getElementById("tf-open-chat-page-link");
  if (link) {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      if (currentTaskId) window.location.href = `/chat?task_id=${currentTaskId}`;
    });
  }
});

function showDominoModal(diff, onConfirm) {
  const list = document.getElementById("domino-list");
  list.innerHTML = diff.map(d => `
    <div class="flex between" style="padding:6px 0;border-bottom:1px solid var(--border)">
      <span>${d.name}</span>
      <span class="muted">${d.old_end || "?"} → ${d.new_end} ${d.delta_days ? `(${d.delta_days > 0 ? "+" : ""}${d.delta_days} j)` : ""}</span>
    </div>`).join("");
  pendingConfirmAction = onConfirm;
  document.getElementById("domino-modal-overlay").classList.remove("hidden");
}
function cancelDomino() {
  document.getElementById("domino-modal-overlay").classList.add("hidden");
  pendingConfirmAction = null;
  _tmReload();
}
async function confirmDomino() {
  document.getElementById("domino-modal-overlay").classList.add("hidden");
  if (pendingConfirmAction) await pendingConfirmAction();
  pendingConfirmAction = null;
}
