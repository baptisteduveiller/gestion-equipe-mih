let volunteers_data = [];
let currentVolunteerId = null;

async function loadVolunteers() {
  volunteers_data = await apiFetch("/api/volunteers");
  renderVolunteers();
  loadConflicts();
}

async function loadConflicts() {
  const res = await apiFetch("/api/conflicts");
  const banner = document.getElementById("conflicts-banner");
  if (res.conflicts.length === 0) { banner.classList.add("hidden"); return; }
  banner.classList.remove("hidden");
  document.getElementById("conflicts-list").innerHTML = res.conflicts.map(c => `
    <div>⚠️ <strong>${c.person}</strong> est assigné(e) à "${c.task1.name}" et "${c.task2.name}" en même temps.</div>
  `).join("");
}

function renderVolunteers() {
  const container = document.getElementById("volunteers-list");
  container.innerHTML = volunteers_data.map(v => `
    <div class="card" style="cursor:pointer" onclick="openVolunteerModal(${v.id})">
      <div class="flex between">
        <strong>${v.name}</strong>
        <span class="muted" style="font-size:12px">${v.total_hours}h cumulées</span>
      </div>
      <div class="muted" style="font-size:13px">${v.phone || ""} ${v.email ? "· " + v.email : ""}</div>
      ${v.skills ? `<div style="font-size:13px;margin-top:6px">🛠️ ${v.skills}</div>` : ""}
      ${v.unavailabilities.length ? `<div style="font-size:12px;margin-top:6px" class="muted">Indisponible : ${v.unavailabilities.map(u => u.start_date + " → " + u.end_date).join(", ")}</div>` : ""}
    </div>
  `).join("") || '<p class="muted">Aucun bénévole enregistré.</p>';
}

function openNewVolunteerModal() {
  currentVolunteerId = null;
  document.getElementById("volunteer-modal-title").textContent = "Nouveau bénévole";
  document.getElementById("vf-name").value = "";
  document.getElementById("vf-phone").value = "";
  document.getElementById("vf-email").value = "";
  document.getElementById("vf-skills").value = "";
  document.getElementById("vf-notes").value = "";
  document.getElementById("vf-unavailabilities").innerHTML = "";
  document.getElementById("vf-tasks").innerHTML = "";
  document.getElementById("volunteer-modal-overlay").classList.remove("hidden");
}

async function openVolunteerModal(id) {
  currentVolunteerId = id;
  const v = volunteers_data.find(x => x.id === id);
  document.getElementById("volunteer-modal-title").textContent = v.name;
  document.getElementById("vf-name").value = v.name;
  document.getElementById("vf-phone").value = v.phone || "";
  document.getElementById("vf-email").value = v.email || "";
  document.getElementById("vf-skills").value = v.skills || "";
  document.getElementById("vf-notes").value = v.notes || "";
  document.getElementById("vf-unavailabilities").innerHTML = v.unavailabilities.map(u => `
    <div class="flex between"><span>${u.start_date} → ${u.end_date} ${u.reason ? "(" + u.reason + ")" : ""}</span>
    <button type="button" class="secondary" onclick="removeUnavailability(${u.id})">✕</button></div>
  `).join("") || '<p class="muted">Aucune</p>';

  const tasks = await apiFetch(`/api/volunteers/${id}/tasks`);
  document.getElementById("vf-tasks").innerHTML = tasks.map(t => `
    <div class="flex between" style="padding:4px 0">
      <span>${t.task_name} ${t.start_date ? "(" + t.start_date + (t.start_time ? " " + t.start_time.slice(0, 5) : "") + (t.end_time ? "-" + t.end_time.slice(0, 5) : "") + ")" : ""}</span>
      <button type="button" class="secondary" onclick="emailDraft(${id}, ${t.task_id})">✉️ Email dispo</button>
    </div>
  `).join("") || '<p class="muted">Aucune tâche assignée sur ce projet</p>';

  document.getElementById("volunteer-modal-overlay").classList.remove("hidden");
}

function closeVolunteerModal() {
  document.getElementById("volunteer-modal-overlay").classList.add("hidden");
}

async function saveVolunteer() {
  const payload = {
    name: document.getElementById("vf-name").value,
    phone: document.getElementById("vf-phone").value || null,
    email: document.getElementById("vf-email").value || null,
    skills: document.getElementById("vf-skills").value || null,
    notes: document.getElementById("vf-notes").value || null,
  };
  if (currentVolunteerId) {
    await apiFetch(`/api/volunteers/${currentVolunteerId}`, { method: "PATCH", body: JSON.stringify(payload) });
  } else {
    await apiFetch("/api/volunteers", { method: "POST", body: JSON.stringify(payload) });
  }
  closeVolunteerModal();
  await loadVolunteers();
}

async function deleteCurrentVolunteer() {
  if (!currentVolunteerId) { closeVolunteerModal(); return; }
  if (!confirm("Supprimer ce bénévole ?")) return;
  await apiFetch(`/api/volunteers/${currentVolunteerId}`, { method: "DELETE" });
  closeVolunteerModal();
  await loadVolunteers();
}

async function addUnavailability() {
  const start = document.getElementById("vf-unavail-start").value;
  const end = document.getElementById("vf-unavail-end").value;
  const reason = document.getElementById("vf-unavail-reason").value || null;
  if (!currentVolunteerId || !start || !end) { showToast("Enregistrez d'abord le bénévole."); return; }
  await apiFetch(`/api/volunteers/${currentVolunteerId}/unavailabilities`, { method: "POST", body: JSON.stringify({ start_date: start, end_date: end, reason }) });
  await loadVolunteers();
  openVolunteerModal(currentVolunteerId);
}

async function removeUnavailability(unavailId) {
  await apiFetch(`/api/volunteers/${currentVolunteerId}/unavailabilities/${unavailId}`, { method: "DELETE" });
  await loadVolunteers();
  openVolunteerModal(currentVolunteerId);
}

async function emailDraft(volunteerId, taskId) {
  const draft = await apiFetch(`/api/volunteers/${volunteerId}/email-draft?task_id=${taskId}`);
  if (!draft.to) { showToast("Ce bénévole n'a pas d'adresse email enregistrée."); return; }
  const url = `mailto:${encodeURIComponent(draft.to)}?subject=${encodeURIComponent(draft.subject)}&body=${encodeURIComponent(draft.body)}`;
  window.location.href = url;
}

document.addEventListener("DOMContentLoaded", loadVolunteers);
