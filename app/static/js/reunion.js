let reportData = null;
let reportView = "chrono";
let agendaNotes = [];
let reportNotes = [];

const REPORT_ACTION_ICONS = {
  task_created: "➕", task_updated: "✏️", task_deleted: "🗑️", task_moved: "↔️",
  task_shifted_domino: "⏩", dependency_added: "🔗", dependency_updated: "🔗", dependency_removed: "✂️",
  assignment_added: "👤", assignment_status_updated: "✅", assignment_removed: "👤",
  volunteer_created: "➕", volunteer_updated: "✏️", volunteer_deleted: "🗑️",
};

async function loadAgenda() {
  const a = await apiFetch("/api/meeting/agenda");
  agendaNotes = a.notes;
  renderNotesList("agenda");

  let html = "";
  html += section("🔴 Tâches en retard", a.late_tasks.map(t => t.name));
  html += section(`🟢 Tâches à venir (14 jours)`, a.upcoming_tasks.map(t => t.name));
  html += section("❓ Tâches sans responsable", a.unassigned_tasks.map(t => t.name));
  html += section("⏳ Disponibilités à confirmer", a.to_confirm.map(t => `${t.person} — ${t.task_name}`));
  html += section("💰 Alertes budgétaires", a.budget_alerts.map(al => `${al.category} : écart de ${al.deviation_percent}%`));
  document.getElementById("agenda-content").innerHTML = html || '<p class="muted">Rien à signaler.</p>';
}

async function loadReport() {
  reportData = await apiFetch("/api/meeting/report");
  reportNotes = reportData.notes;
  renderNotesList("report");
  renderReport();
}

function renderReport() {
  const r = reportData;
  let html = `<p class="muted" style="font-size:12px">Depuis le ${new Date(r.since).toLocaleString("fr-FR")}</p>`;

  if (r.entries.length === 0) {
    html += '<p class="muted">Aucune activité enregistrée depuis la dernière réunion.</p>';
  } else if (reportView === "chrono") {
    html += '<ul style="margin:4px 0 0 18px;padding:0;font-size:13px">' + r.entries.map(e =>
      `<li>${REPORT_ACTION_ICONS[e.action] || "•"} ${escapeReportHtml(e.description)}
        <span class="muted" style="font-size:11px">(${new Date(e.created_at).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })})</span></li>`
    ).join("") + "</ul>";
  } else {
    const byUser = {};
    for (const e of r.entries) {
      (byUser[e.user_name] = byUser[e.user_name] || []).push(e);
    }
    for (const [userName, entries] of Object.entries(byUser)) {
      html += section(`👤 ${userName} (${entries.length})`, entries.map(e => `${REPORT_ACTION_ICONS[e.action] || "•"} ${e.description}`));
    }
  }
  html += `<p class="mt">💬 ${r.messages_count} message(s) dans le chat</p>`;
  document.getElementById("report-content").innerHTML = html;
}

function escapeReportHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function section(title, items) {
  if (!items.length) return "";
  return `<div class="mt"><strong style="font-size:13px">${title}</strong><ul style="margin:4px 0 0 18px;padding:0;font-size:13px">
    ${items.map(i => `<li>${i}</li>`).join("")}
  </ul></div>`;
}

// ---- Notes personnelles en liste (ajout / édition / suppression unitaire) ----
function renderNotesList(sectionName) {
  const notes = sectionName === "agenda" ? agendaNotes : reportNotes;
  const container = document.getElementById(`${sectionName}-notes-list`);
  container.innerHTML = notes.map(n => `
    <div class="flex between mt" data-note-id="${n.id}">
      <span class="note-content" style="flex:1;cursor:text" ondblclick="startEditNote(${n.id}, '${sectionName}')">${escapeReportHtml(n.content)}</span>
      <button type="button" class="secondary" onclick="startEditNote(${n.id}, '${sectionName}')">✏️</button>
      <button type="button" class="secondary" onclick="deleteNote(${n.id}, '${sectionName}')">✕</button>
    </div>
  `).join("") || '<p class="muted" style="font-size:13px">Aucune note.</p>';
}

async function addNote(sectionName) {
  const input = document.getElementById(`${sectionName}-note-input`);
  const content = input.value.trim();
  if (!content) return;
  const note = await apiFetch("/api/meeting/notes", { method: "POST", body: JSON.stringify({ section: sectionName, content }) });
  if (sectionName === "agenda") agendaNotes.push(note); else reportNotes.push(note);
  input.value = "";
  renderNotesList(sectionName);
}

function startEditNote(noteId, sectionName) {
  const notes = sectionName === "agenda" ? agendaNotes : reportNotes;
  const note = notes.find(n => n.id === noteId);
  const row = document.querySelector(`[data-note-id="${noteId}"]`);
  row.innerHTML = `
    <input type="text" value="${note.content.replace(/"/g, "&quot;")}" style="flex:1" id="edit-note-${noteId}">
    <button type="button" class="secondary" onclick="saveEditNote(${noteId}, '${sectionName}')">✓</button>
  `;
  document.getElementById(`edit-note-${noteId}`).focus();
}

async function saveEditNote(noteId, sectionName) {
  const content = document.getElementById(`edit-note-${noteId}`).value.trim();
  if (!content) return;
  await apiFetch(`/api/meeting/notes/${noteId}`, { method: "PATCH", body: JSON.stringify({ content }) });
  const notes = sectionName === "agenda" ? agendaNotes : reportNotes;
  const note = notes.find(n => n.id === noteId);
  note.content = content;
  renderNotesList(sectionName);
}

async function deleteNote(noteId, sectionName) {
  await apiFetch(`/api/meeting/notes/${noteId}`, { method: "DELETE" });
  if (sectionName === "agenda") agendaNotes = agendaNotes.filter(n => n.id !== noteId);
  else reportNotes = reportNotes.filter(n => n.id !== noteId);
  renderNotesList(sectionName);
}

async function closeMeeting() {
  if (!confirm("Clôturer cette réunion ? Le compte-rendu redémarrera à partir de maintenant.")) return;
  await apiFetch("/api/meeting/close", { method: "POST" });
  showToast("Réunion clôturée.");
  await loadAgenda();
  await loadReport();
}

document.addEventListener("DOMContentLoaded", () => {
  loadAgenda();
  loadReport();
  document.querySelectorAll(".report-view-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      reportView = btn.dataset.view;
      document.querySelectorAll(".report-view-btn").forEach(b => b.classList.toggle("active", b === btn));
      renderReport();
    });
  });
  document.getElementById("agenda-note-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); addNote("agenda"); }
  });
  document.getElementById("report-note-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); addNote("report"); }
  });
});
