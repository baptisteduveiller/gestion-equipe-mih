// Page « Signalements » des organisateurs
const REPORT_LABELS = { new: "Nouveau", seen: "Vu", done: "Traité" };

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function loadReports() {
  const rows = await apiFetch("/api/reports");
  const box = document.getElementById("reports-list");
  if (!rows.length) { box.innerHTML = '<div class="card muted">Aucun signalement pour l\'instant.</div>'; return; }
  box.innerHTML = rows.map(r => {
    const when = new Date(r.created_at + "Z").toLocaleString("fr-BE", { dateStyle: "short", timeStyle: "short" });
    const border = r.status === "new" ? "border:2px solid var(--primary)" : "";
    return `
    <div class="card mb" style="${border}">
      <div class="flex between wrap">
        <strong>${esc(r.author)}${r.phone ? ` <a href="tel:${esc(r.phone)}" style="font-weight:400;font-size:13px">📞 ${esc(r.phone)}</a>` : ""}</strong>
        <span class="muted" style="font-size:12px">${when} · ${REPORT_LABELS[r.status]}</span>
      </div>
      ${r.description ? `<p style="white-space:pre-wrap;margin:8px 0">${esc(r.description)}</p>` : ""}
      ${r.has_photo ? `<a href="/reports/photo/${r.id}" target="_blank" rel="noopener"><img src="/reports/photo/${r.id}" alt="Photo du signalement" loading="lazy" style="max-width:100%;max-height:320px;border-radius:12px;display:block"></a>` : ""}
      ${r.reply ? `<div style="margin:8px 0;padding:8px 12px;border-left:3px solid var(--primary);background:var(--bg)"><small class="muted">💌 Ta réponse${r.replied_by ? " (" + esc(r.replied_by) + ")" : ""}</small><div style="white-space:pre-wrap">${esc(r.reply)}</div></div>` : ""}
      <div class="hidden" id="reply-box-${r.id}" style="margin-top:8px">
        <textarea id="reply-text-${r.id}" rows="3" maxlength="2000" placeholder="Écris une réponse pour ${esc(r.author.split(" ")[0])}" style="width:100%">${esc(r.reply || "")}</textarea>
        <button type="button" onclick="sendReportReply(${r.id})" style="margin-top:6px">➤ Envoyer la réponse</button>
      </div>
      <div class="flex mt" style="margin-top:10px">
        ${r.status !== "done" ? `<button type="button" onclick="setReportStatus(${r.id}, 'done')">✅ Marquer comme traité</button>` : `<button type="button" class="secondary" onclick="setReportStatus(${r.id}, 'new')">Rouvrir</button>`}
        <button type="button" class="link" onclick="toggleReplyBox(${r.id})">✉️ ${r.reply ? "Modifier la réponse" : "Répondre"}</button>
        ${r.status === "new" ? `<button type="button" class="link" onclick="setReportStatus(${r.id}, 'seen')">Marquer comme vu</button>` : ""}
        <button type="button" class="link danger" onclick="deleteReport(${r.id})" style="margin-left:auto">🗑️ Supprimer</button>
      </div>
    </div>`;
  }).join("");
}

function toggleReplyBox(id) {
  const box = document.getElementById("reply-box-" + id);
  box.classList.toggle("hidden");
  if (!box.classList.contains("hidden")) document.getElementById("reply-text-" + id).focus();
}

async function sendReportReply(id) {
  const text = document.getElementById("reply-text-" + id).value.trim();
  if (!text) { showToast("Écris d'abord quelques mots."); return; }
  try {
    await apiFetch(`/api/reports/${id}/reply`, { method: "POST", body: JSON.stringify({ message: text }) });
    showToast("Réponse envoyée, merci !");
    loadReports();
    updateReportBadge();
  } catch (e) { showToast("Ça n'a pas pris : " + e.message); }
}

async function setReportStatus(id, status) {
  await apiFetch(`/api/reports/${id}/status`, { method: "POST", body: JSON.stringify({ status }) });
  loadReports();
  updateReportBadge();
}

async function deleteReport(id) {
  if (!confirm("Supprimer ce signalement et sa photo définitivement ?")) return;
  await apiFetch(`/api/reports/${id}`, { method: "DELETE" });
  loadReports();
  updateReportBadge();
}

async function updateReportBadge() {
  const d = await apiFetch("/api/reports/count");
  document.querySelectorAll(".nav-badge").forEach(b => { b.textContent = d.new; b.classList.toggle("hidden", !d.new); });
}

loadReports();
