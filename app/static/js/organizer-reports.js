// Signalements des bénévoles, version téléphone (ton doux, un geste par action).
const M_LABELS = { new: "Nouveau", seen: "Vu", done: "Pris en charge" };
let mReports = [];

function rEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function rWhen(iso) {
  const d = new Date(iso + "Z");
  const today = new Date();
  const time = d.toLocaleTimeString("fr-BE", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === today.toDateString()) return "Aujourd'hui à " + time;
  const y = new Date(today.getTime() - 86400000);
  if (d.toDateString() === y.toDateString()) return "Hier à " + time;
  return d.toLocaleDateString("fr-BE", { day: "numeric", month: "short" }) + " à " + time;
}

function rCard(r) {
  const phone = r.phone ? `<a class="v-link-btn" href="tel:${rEsc(r.phone)}" style="display:inline-block">📞 Appeler ${rEsc(r.author.split(" ")[0])}</a>` : "";
  const photo = r.has_photo ? `<a href="/reports/photo/${r.id}" target="_blank" rel="noopener"><img class="v-photo-preview" src="/reports/photo/${r.id}" alt="Photo envoyée par ${rEsc(r.author)}" loading="lazy"></a>` : "";
  const primary = r.status !== "done"
    ? `<button type="button" class="v-btn v-btn--primary r-act" data-id="${r.id}" data-status="done"><span aria-hidden="true">✅</span> C'est pris en charge</button>`
    : `<button type="button" class="v-btn v-btn--secondary r-act" data-id="${r.id}" data-status="new">Rouvrir</button>`;
  const seen = r.status === "new" ? `<button type="button" class="v-link-btn r-act" data-id="${r.id}" data-status="seen">👀 Je l'ai vu</button>` : "";
  return `
  <div class="v-card${r.status === "new" ? " r-new" : ""}">
    <div class="v-row" style="border:0;padding-top:0">
      <strong>${rEsc(r.author)}</strong>
      <span class="v-chip ${r.status === "done" ? "v-chip--ok" : ""}">${M_LABELS[r.status]}</span>
    </div>
    <div class="v-muted">${rWhen(r.created_at)}</div>
    ${photo}
    ${r.description ? `<div class="v-line" style="white-space:pre-wrap">${rEsc(r.description)}</div>` : ""}
    ${r.reply ? `<div class="v-reply"><small>💌 Ta réponse${r.replied_by ? " (" + rEsc(r.replied_by.split(" ")[0]) + ")" : ""}</small><div style="white-space:pre-wrap">${rEsc(r.reply)}</div></div>` : ""}
    <div class="r-reply-box hidden" id="r-box-${r.id}">
      <textarea class="v-textarea" rows="3" maxlength="2000" id="r-text-${r.id}" placeholder="Écris une réponse pour ${rEsc(r.author.split(" ")[0])}">${rEsc(r.reply || "")}</textarea>
      <button type="button" class="v-btn v-btn--primary r-send" data-id="${r.id}"><span aria-hidden="true">➤</span> Envoyer la réponse</button>
    </div>
    <div style="margin-top:12px" id="r-main-${r.id}">${primary}</div>
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;margin-top:4px">
      <span>${phone}<button type="button" class="v-link-btn r-reply" data-id="${r.id}">✉️ ${r.reply ? "Modifier la réponse" : "Répondre"}</button>${seen}</span>
      <button type="button" class="v-link-btn r-del" data-id="${r.id}" style="color:var(--mih-ink-soft)">Supprimer</button>
    </div>
  </div>`;
}

function rRender() {
  const box = document.getElementById("m-reports");
  if (!mReports.length) {
    box.innerHTML = `<div class="v-card" style="text-align:center"><span class="v-chip v-chip--ok">Tout est calme</span><div class="v-line" style="margin-top:10px">Aucun message pour l'instant. Les bénévoles ont tout sous la main !</div></div>`;
    return;
  }
  const groups = [
    ["Du nouveau", mReports.filter(r => r.status === "new")],
    ["Déjà vus", mReports.filter(r => r.status === "seen")],
    ["Pris en charge, merci !", mReports.filter(r => r.status === "done")],
  ];
  box.innerHTML = groups.filter(g => g[1].length).map(g => `<div class="v-section">${g[0]} <span class="v-muted">(${g[1].length})</span></div>` + g[1].map(rCard).join("")).join("");
}

async function rLoad() {
  try { mReports = await apiFetch("/api/reports"); rRender(); }
  catch (e) { document.getElementById("m-reports").innerHTML = '<div class="v-card v-muted">Impossible de charger les messages pour le moment. Réessaie dans un instant.</div>'; }
}

document.addEventListener("click", async (e) => {
  const act = e.target.closest(".r-act");
  if (act) {
    try {
      await apiFetch(`/api/reports/${act.dataset.id}/status`, { method: "POST", body: JSON.stringify({ status: act.dataset.status }) });
      showToast(act.dataset.status === "done" ? "Merci, c'est noté !" : "C'est noté.");
      await rLoad();
    } catch (err) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
    return;
  }
  const reply = e.target.closest(".r-reply");
  if (reply) {
    const box = document.getElementById("r-box-" + reply.dataset.id);
    box.classList.toggle("hidden");
    const open = !box.classList.contains("hidden");
    document.getElementById("r-main-" + reply.dataset.id).classList.toggle("hidden", open);  // un seul gros bouton à la fois
    if (open) document.getElementById("r-text-" + reply.dataset.id).focus();
    return;
  }
  const send = e.target.closest(".r-send");
  if (send) {
    const text = document.getElementById("r-text-" + send.dataset.id).value.trim();
    if (!text) { showToast("Écris d'abord quelques mots."); return; }
    send.disabled = true;
    try {
      await apiFetch(`/api/reports/${send.dataset.id}/reply`, { method: "POST", body: JSON.stringify({ message: text }) });
      showToast("Réponse envoyée, merci !");
      await rLoad();
    } catch (err) { showToast("Ça n'a pas pris. Réessaie dans un instant."); send.disabled = false; }
    return;
  }
  const del = e.target.closest(".r-del");
  if (del && confirm("Supprimer ce message et sa photo définitivement ?")) {
    try { await apiFetch(`/api/reports/${del.dataset.id}`, { method: "DELETE" }); await rLoad(); }
    catch (err) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
  }
});

rLoad();
