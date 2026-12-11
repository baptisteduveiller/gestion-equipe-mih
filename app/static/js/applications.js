// Candidatures de bénévoles reçues depuis le site (onglet Ressources)
function escHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function formatAppDate(iso) {
  if (!iso) return "";
  return new Date(iso + "Z").toLocaleString("fr-BE", { dateStyle: "short", timeStyle: "short" });
}

async function loadApplications() {
  let rows = [];
  try { rows = await apiFetch("/api/volunteer-applications"); } catch (e) { return; }
  const pending = rows.filter(a => a.status === "new");
  const done = rows.filter(a => a.status !== "new");
  const section = document.getElementById("applications-section");
  section.classList.toggle("hidden", rows.length === 0);
  document.getElementById("applications-title").textContent = pending.length === 0 ? "Aucune nouvelle candidature"
    : pending.length === 1 ? "1 nouvelle candidature à traiter" : `${pending.length} nouvelles candidatures à traiter`;
  document.getElementById("applications-list").innerHTML = pending.map(a => `
    <div class="application-row">
      <div class="flex between wrap">
        <span class="name">${escHtml(a.name)}</span>
        <span class="muted" style="font-size:12px">reçue le ${formatAppDate(a.created_at)}</span>
      </div>
      <div class="muted" style="font-size:13px">${escHtml(a.email)}${a.phone ? " · " + escHtml(a.phone) : ""}</div>
      ${a.availability ? `<div style="font-size:13px;margin-top:6px">📅 ${escHtml(a.availability)}</div>` : ""}
      ${a.wishes ? `<div style="font-size:13px;margin-top:4px">🛠️ ${escHtml(a.wishes)}</div>` : ""}
      <div class="actions">
        <button type="button" onclick="acceptApplication(${a.id})">✅ Accepter</button>
        <button type="button" class="secondary" onclick="refuseApplication(${a.id})">Refuser</button>
      </div>
      <div class="muted" style="font-size:11px;margin-top:6px">Consentement RGPD donné le ${formatAppDate(a.consent_at)} · « Accepter » crée la fiche bénévole ; « Refuser » ne supprime rien.</div>
    </div>
  `).join("") || `<p class="muted">Rien à traiter pour le moment.</p>`;
  document.getElementById("applications-history").classList.toggle("hidden", done.length === 0);
  document.getElementById("applications-history-list").innerHTML = done.map(a => `
    <div class="flex between" style="font-size:13px;padding:4px 0">
      <span>${a.status === "accepted" ? "✅" : "❌"} ${escHtml(a.name)} <span class="muted">(${escHtml(a.email)})</span></span>
      <button type="button" class="link danger" onclick="deleteApplication(${a.id})">Supprimer</button>
    </div>
  `).join("");
}

async function acceptApplication(id) {
  try {
    await apiFetch(`/api/volunteer-applications/${id}/accept`, { method: "POST" });
    showToast("Candidature acceptée : la fiche bénévole est créée.");
    loadApplications();
    if (typeof loadVolunteers === "function") loadVolunteers();
  } catch (e) { showToast(e.message); }
}

async function refuseApplication(id) {
  if (!confirm("Refuser cette candidature ?")) return;
  try {
    await apiFetch(`/api/volunteer-applications/${id}/refuse`, { method: "POST" });
    showToast("Candidature refusée.");
    loadApplications();
  } catch (e) { showToast(e.message); }
}

async function deleteApplication(id) {
  if (!confirm("Supprimer définitivement cette candidature (et les données personnelles associées) ?")) return;
  await apiFetch(`/api/volunteer-applications/${id}`, { method: "DELETE" });
  loadApplications();
}

loadApplications();
