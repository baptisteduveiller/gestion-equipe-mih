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

const DURATION_UNIT_TO_DAYS = { hour: 1 / 24, day: 1, week: 7, month: 30 };

function daysToUnitValue(days, unit) {
  const factor = DURATION_UNIT_TO_DAYS[unit] || 1;
  return Math.round((days / factor) * 100) / 100;
}
function unitValueToDays(value, unit) {
  const factor = DURATION_UNIT_TO_DAYS[unit] || 1;
  return value * factor;
}

function populateSelects() {
  const catSelect = document.getElementById("tf-category");
  catSelect.innerHTML = _tmCategories.map(c => `<option value="${c.id}">${c.name}</option>`).join("");

  const depSelect = document.getElementById("tf-dep-select");
  depSelect.innerHTML = _tmTasks.filter(t => t.id !== currentTaskId).map(t => `<option value="${t.id}">${t.name}</option>`).join("");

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
  document.getElementById("tf-name").value = "";
  document.getElementById("tf-category").value = context.category_id || "";
  document.getElementById("tf-duration").value = 1;
  document.getElementById("tf-duration-unit").value = "day";
  _lastDurationUnit = "day";
  document.getElementById("tf-milestone").checked = false;
  document.getElementById("tf-mode-independent").checked = true;
  document.getElementById("tf-start-date").value = window.TODAY_ISO || "";
  document.getElementById("tf-end-date").value = "";
  document.getElementById("tf-anchor-offset").value = 0;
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
  updateTimingFieldsVisibility();
  document.getElementById("task-modal-overlay").classList.remove("hidden");
  _tmSetChatEnabled(false);
}

function openTaskModal(taskId) {
  currentTaskId = taskId;
  creatingTaskContext = null;
  const t = tmTaskById(taskId);
  populateSelects();
  document.getElementById("task-modal-title").textContent = t.name;
  document.getElementById("tf-name").value = t.name;
  document.getElementById("tf-category").value = t.category_id || "";
  document.getElementById("tf-duration-unit").value = t.duration_unit || "day";
  document.getElementById("tf-duration").value = daysToUnitValue(t.duration_days, t.duration_unit || "day");
  _lastDurationUnit = t.duration_unit || "day";
  document.getElementById("tf-milestone").checked = t.is_milestone;

  if (t.anchor === "before_j") { document.getElementById("tf-mode-before").checked = true; }
  else if (t.anchor === "after_j") { document.getElementById("tf-mode-after").checked = true; }
  else { document.getElementById("tf-mode-independent").checked = true; }
  document.getElementById("tf-anchor-offset").value = t.anchor_offset_days;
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

  document.getElementById("tf-dependencies-list").innerHTML = t.dependencies.map(d => {
    const pred = tmTaskById(d.depends_on_task_id);
    return `<div class="flex between mt">
      <span style="flex:2">${pred ? pred.name : "?"}</span>
      <input type="number" value="${d.lag_days}" style="flex:1" id="dep-lag-${d.id}" title="délai en jours (- possible)">
      <button type="button" class="secondary" onclick="saveDependencyLag(${taskId}, ${d.id})">✓</button>
      <button type="button" class="secondary" onclick="removeDependency(${taskId}, ${d.id})">✕</button>
    </div>`;
  }).join("") || '<p class="muted">Aucune</p>';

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

  updateTimingFieldsVisibility();
  document.getElementById("task-modal-overlay").classList.remove("hidden");
  _tmSetChatEnabled(true);
  loadTaskChatMessages(taskId);
}

function closeTaskModal() {
  document.getElementById("task-modal-overlay").classList.add("hidden");
}

function updateTimingFieldsVisibility() {
  const mode = document.getElementById("tf-mode-before").checked ? "before" :
    document.getElementById("tf-mode-after").checked ? "after" : "independent";
  document.getElementById("tf-independent-fields").classList.toggle("hidden", mode !== "independent");
  document.getElementById("tf-anchor-fields").classList.toggle("hidden", mode === "independent");
  document.getElementById("tf-anchor-label").textContent = mode === "before"
    ? "Doit finir X jours avant le jour J" : "Démarre X jours après le jour J";
}
let _lastDurationUnit = "day";
document.addEventListener("change", (e) => {
  if (e.target.name === "tf-timing-mode") updateTimingFieldsVisibility();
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
  const mode = document.getElementById("tf-mode-before").checked ? "before_j" :
    document.getElementById("tf-mode-after").checked ? "after_j" : null;

  const responsibleIds = Array.from(document.querySelectorAll(".tf-resp-checkbox:checked")).map(cb => parseInt(cb.value));

  const durationUnit = document.getElementById("tf-duration-unit").value;
  const durationValue = parseFloat(document.getElementById("tf-duration").value) || 1;

  const payload = {
    name: document.getElementById("tf-name").value,
    category_id: document.getElementById("tf-category").value ? parseInt(document.getElementById("tf-category").value) : null,
    duration_days: unitValueToDays(durationValue, durationUnit),
    duration_unit: durationUnit,
    is_milestone: document.getElementById("tf-milestone").checked,
    anchor: mode,
    anchor_offset_days: parseInt(document.getElementById("tf-anchor-offset").value) || 0,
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
  if (mode === null) {
    payload.start_date = document.getElementById("tf-start-date").value;
    payload.clear_dates = false;
  } else {
    payload.clear_dates = true;
  }

  if (currentTaskId) {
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
    await apiFetch("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
  }
  closeTaskModal();
  await _tmReload();
}

async function deleteCurrentTask() {
  if (!currentTaskId) return;
  if (!confirm("Supprimer cette tâche (et ses sous-tâches) ?")) return;
  await apiFetch(`/api/tasks/${currentTaskId}`, { method: "DELETE" });
  closeTaskModal();
  await _tmReload();
}

async function addDependency() {
  const depId = parseInt(document.getElementById("tf-dep-select").value);
  const lag = parseInt(document.getElementById("tf-dep-lag").value) || 0;
  if (!currentTaskId || !depId) return;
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

async function saveDependencyLag(taskId, dependencyId) {
  const lag = parseInt(document.getElementById(`dep-lag-${dependencyId}`).value) || 0;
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
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

async function loadTaskChatMessages(taskId) {
  const container = document.getElementById("tf-chat-messages");
  container.innerHTML = "";
  const messages = await apiFetch(`/api/chat/messages?task_id=${taskId}`);
  for (const m of messages) _tmAppendChatMessage(m);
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
