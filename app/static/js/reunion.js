async function loadAgenda() {
  const a = await apiFetch("/api/meeting/agenda");
  document.getElementById("agenda-notes").value = a.agenda_notes;

  let html = "";
  html += section("🔴 Tâches en retard", a.late_tasks.map(t => t.name));
  html += section(`🟢 Tâches à venir (14 jours)`, a.upcoming_tasks.map(t => t.name));
  html += section("❓ Tâches sans responsable", a.unassigned_tasks.map(t => t.name));
  html += section("⏳ Disponibilités à confirmer", a.to_confirm.map(t => `${t.person} — ${t.task_name}`));
  html += section("💰 Alertes budgétaires", a.budget_alerts.map(al => `${al.category} : écart de ${al.deviation_percent}%`));
  document.getElementById("agenda-content").innerHTML = html || '<p class="muted">Rien à signaler.</p>';
}

async function loadReport() {
  const r = await apiFetch("/api/meeting/report");
  document.getElementById("report-notes").value = r.report_notes;

  let html = `<p class="muted" style="font-size:12px">Depuis le ${new Date(r.since).toLocaleString("fr-FR")}</p>`;
  html += section("➕ Tâches créées", r.created_tasks.map(t => t.name));
  html += section("✏️ Tâches modifiées", r.modified_tasks.map(t => t.name));
  html += section("✅ Tâches terminées", r.done_tasks.map(t => t.name));
  html += `<p>💬 ${r.messages_count} message(s) dans le chat</p>`;
  document.getElementById("report-content").innerHTML = html;
}

function section(title, items) {
  if (!items.length) return "";
  return `<div class="mt"><strong style="font-size:13px">${title}</strong><ul style="margin:4px 0 0 18px;padding:0;font-size:13px">
    ${items.map(i => `<li>${i}</li>`).join("")}
  </ul></div>`;
}

async function saveNotes() {
  await apiFetch("/api/meeting/notes", {
    method: "POST",
    body: JSON.stringify({
      agenda_notes: document.getElementById("agenda-notes").value,
      report_notes: document.getElementById("report-notes").value,
    }),
  });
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
});
