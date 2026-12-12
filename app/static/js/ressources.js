// Les textes (noms, compétences…) peuvent venir du formulaire public : toujours les échapper.
function escRes(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

let volunteers_data = [];
let currentVolunteerId = null;
let volunteerSearchTerm = "";
let volunteerSortDir = "asc";

async function loadVolunteers() {
  volunteers_data = await apiFetch("/api/volunteers");
  renderVolunteers();
  loadConflicts();
  openVolunteerFromHash();
}

function openVolunteerFromHash() {
  const match = window.location.hash.match(/^#volunteer-(\d+)$/);
  if (match) {
    const volunteerId = parseInt(match[1]);
    if (volunteers_data.some(v => v.id === volunteerId)) openVolunteerModal(volunteerId);
  }
}

async function loadConflicts() {
  const res = await apiFetch("/api/conflicts");
  const banner = document.getElementById("conflicts-banner");
  if (res.conflicts.length === 0) { banner.classList.add("hidden"); return; }
  banner.classList.remove("hidden");
  document.getElementById("conflicts-list").innerHTML = res.conflicts.map(c => `
    <div>⚠️ <strong>${escRes(c.person)}</strong> est assigné(e) à "${escRes(c.task1.name)}" et "${escRes(c.task2.name)}" en même temps.</div>
  `).join("");
}

function renderVolunteers() {
  const container = document.getElementById("volunteers-list");
  let list = volunteers_data.filter(v => v.name.toLowerCase().includes(volunteerSearchTerm.toLowerCase()));
  list = list.slice().sort((a, b) => volunteerSortDir === "asc" ? a.name.localeCompare(b.name) : b.name.localeCompare(a.name));
  container.innerHTML = list.map(v => `
    <div class="card tile" onclick="openVolunteerModal(${v.id})">
      <div class="flex between">
        <div class="tile-name">${escRes(v.name)}</div>
        <span class="muted" style="font-size:12px">${v.assignment_count ? v.assignment_count + " tâche" + (v.assignment_count > 1 ? "s" : "") : ""}</span>
      </div>
      <div class="muted" style="font-size:13px">${escRes(v.phone || "")} ${v.email ? "· " + escRes(v.email) : ""}</div>
      ${v.skills ? `<div style="font-size:13px;margin-top:6px">🛠️ ${escRes(v.skills)}</div>` : ""}
      ${v.unavailabilities.length ? `<div style="font-size:12px;margin-top:6px" class="muted">Indisponible : ${escRes(v.unavailabilities.map(u => u.start_date + " → " + u.end_date).join(", "))}</div>` : ""}
    </div>
  `).join("") || `<p class="muted">${volunteers_data.length ? "Aucun bénévole ne correspond à la recherche." : "Aucun bénévole enregistré."}</p>`;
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
    <div class="flex between"><span>${escRes(u.start_date)} → ${escRes(u.end_date)} ${u.reason ? "(" + escRes(u.reason) + ")" : ""}</span>
    <button type="button" class="link" onclick="removeUnavailability(${u.id})" aria-label="Retirer">✕</button></div>
  `).join("") || '<p class="muted">Aucune</p>';

  const tasks = await apiFetch(`/api/volunteers/${id}/tasks`);
  document.getElementById("vf-tasks").innerHTML = tasks.map(t => `
    <div class="flex between" style="padding:4px 0">
      <label class="flex" style="flex:1"><input type="checkbox" class="vf-task-checkbox" value="${t.task_id}" style="width:auto">
        ${escRes(t.task_name)} ${t.start_date ? "(" + escRes(t.start_date + (t.start_time ? " " + t.start_time.slice(0, 5) : "") + (t.end_time ? "-" + t.end_time.slice(0, 5) : "")) + ")" : ""}
      </label>
      <button type="button" class="link" onclick="emailDraft(${id}, ${t.task_id})">✉️ Email dispo</button>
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
  openEmailPreview(draft);
}

async function emailDraftMulti() {
  const ids = Array.from(document.querySelectorAll(".vf-task-checkbox:checked")).map(cb => cb.value);
  if (ids.length === 0) { showToast("Cochez au moins une tâche pour un email groupé."); return; }
  const draft = await apiFetch(`/api/volunteers/${currentVolunteerId}/email-draft-multi?task_ids=${ids.join(",")}`);
  openEmailPreview(draft);
}

function openEmailPreview(draft) {
  document.getElementById("ep-to").value = draft.to || "";
  document.getElementById("ep-subject").value = draft.subject || "";
  document.getElementById("ep-body").value = draft.body || "";
  if (!draft.to) showToast("Ce bénévole n'a pas d'adresse email enregistrée — vous pouvez tout de même copier le texte.");
  document.getElementById("email-preview-overlay").classList.remove("hidden");
}

function closeEmailPreview() {
  document.getElementById("email-preview-overlay").classList.add("hidden");
}

async function copyEmailPreview() {
  const text = document.getElementById("ep-body").value;
  try {
    await navigator.clipboard.writeText(text);
    showToast("Texte copié dans le presse-papier.");
  } catch (e) {
    showToast("Impossible de copier automatiquement : sélectionnez et copiez le texte manuellement.");
  }
}

function openMailClient() {
  const to = document.getElementById("ep-to").value;
  const subject = document.getElementById("ep-subject").value;
  const body = document.getElementById("ep-body").value;
  const url = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
  window.location.href = url;
}

document.addEventListener("DOMContentLoaded", () => {
  loadVolunteers();
  document.getElementById("volunteer-search").addEventListener("input", (e) => {
    volunteerSearchTerm = e.target.value;
    renderVolunteers();
  });
  document.getElementById("volunteer-sort-btn").addEventListener("click", (e) => {
    volunteerSortDir = volunteerSortDir === "asc" ? "desc" : "asc";
    e.target.textContent = volunteerSortDir === "asc" ? "Trier A→Z" : "Trier Z→A";
    renderVolunteers();
  });
});
