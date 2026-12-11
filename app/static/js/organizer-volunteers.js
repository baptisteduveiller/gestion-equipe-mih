// Bénévoles sur téléphone (organisateurs) : accueillir les candidats, retrouver une fiche.
let mbVolunteers = [];
let mbOpenId = null;

function bEsc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function bWhen(iso) {
  if (!iso) return "";
  return new Date(iso + "Z").toLocaleDateString("fr-BE", { day: "numeric", month: "short" });
}

function bNorm(s) { return String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }

function bAppCard(a) {
  return `
  <div class="v-card">
    <div class="v-row" style="border:0;padding-top:0"><strong>${bEsc(a.name)}</strong><span class="v-muted">${bWhen(a.created_at)}</span></div>
    <div class="v-muted">${bEsc(a.email)}${a.phone ? " · " + bEsc(a.phone) : ""}</div>
    ${a.availability ? `<div class="v-line">📅 ${bEsc(a.availability)}</div>` : ""}
    ${a.wishes ? `<div class="v-line">🛠️ ${bEsc(a.wishes)}</div>` : ""}
    <div style="margin-top:12px"><button type="button" class="v-btn v-btn--primary b-accept" data-id="${a.id}" data-name="${bEsc(a.name)}"><span aria-hidden="true">🤝</span> Accueillir dans l'équipe</button></div>
    <div style="margin-top:4px"><button type="button" class="v-link-btn b-refuse" data-id="${a.id}" style="color:var(--mih-ink-soft)">Pas cette fois</button></div>
  </div>`;
}

async function bLoadApps() {
  const box = document.getElementById("mb-apps");
  let rows = [];
  try { rows = await apiFetch("/api/volunteer-applications"); } catch (e) { return; }
  const pending = rows.filter(a => a.status === "new");
  if (!pending.length) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="v-section">🙋 ${pending.length === 1 ? "Quelqu'un a envie" : pending.length + " personnes ont envie"} de donner un coup de main</div>` + pending.map(bAppCard).join("");
}

function bCard(v) {
  const open = mbOpenId === v.id;
  const first = (v.name || "").split(" ")[0];
  return `
  <div class="v-card m-task${open ? " open" : ""}">
    <button type="button" class="m-task-head b-head" data-id="${v.id}" aria-expanded="${open}">
      <span class="m-task-name">${bEsc(v.name)}</span>
      <span class="m-task-meta">${v.assignment_count ? v.assignment_count + " tâche" + (v.assignment_count > 1 ? "s" : "") + " · " + v.total_hours + " h" : "Pas encore de tâche"}</span>
    </button>
    ${open ? `
    <div class="m-steps">
      ${v.skills ? `<div class="v-line">🛠️ ${bEsc(v.skills)}</div>` : ""}
      ${v.notes ? `<div class="v-line" style="white-space:pre-wrap">📝 ${bEsc(v.notes)}</div>` : ""}
      ${v.unavailabilities.length ? `<div class="v-line">🗓️ Pas disponible : ${v.unavailabilities.map(u => bEsc(bWhen(u.start_date + "T00:00:00") === bWhen(u.end_date + "T00:00:00") ? u.start_date : u.start_date + " → " + u.end_date)).join(", ")}</div>` : ""}
      <div style="margin-top:8px">
        ${v.phone ? `<a class="v-link-btn" href="tel:${bEsc(v.phone)}" style="display:inline-block;margin-right:14px">📞 Appeler ${bEsc(first)}</a>` : ""}
        ${v.email ? `<a class="v-link-btn" href="mailto:${bEsc(v.email)}" style="display:inline-block">✉️ Écrire</a>` : ""}
        ${!v.phone && !v.email ? '<span class="v-muted">Pas de coordonnées enregistrées.</span>' : ""}
      </div>
    </div>` : ""}
  </div>`;
}

function bRender() {
  const q = bNorm(document.getElementById("mb-search").value.trim());
  const list = q ? mbVolunteers.filter(v => bNorm(v.name).includes(q) || bNorm(v.skills).includes(q)) : mbVolunteers;
  document.getElementById("mb-count").textContent = mbVolunteers.length ? `(${mbVolunteers.length})` : "";
  document.getElementById("mb-list").innerHTML = list.length ? list.map(bCard).join("")
    : `<div class="v-card" style="text-align:center">${mbVolunteers.length ? "Personne ne correspond à cette recherche." : "Pas encore de bénévole. Les premiers arriveront bientôt !"}</div>`;
}

async function bLoad() {
  try { mbVolunteers = await apiFetch("/api/volunteers"); bRender(); }
  catch (e) { document.getElementById("mb-list").innerHTML = '<div class="v-card v-muted">Impossible de charger les bénévoles pour le moment. Réessaie dans un instant.</div>'; }
}

document.addEventListener("click", async (e) => {
  const acc = e.target.closest(".b-accept");
  if (acc) {
    try {
      await apiFetch(`/api/volunteer-applications/${acc.dataset.id}/accept`, { method: "POST" });
      showToast(`${acc.dataset.name} fait maintenant partie de l'équipe. Bienvenue !`);
      await Promise.all([bLoadApps(), bLoad()]);
    } catch (err) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
    return;
  }
  const ref = e.target.closest(".b-refuse");
  if (ref) {
    if (!confirm("Décliner gentiment cette candidature ? Rien n'est supprimé.")) return;
    try {
      await apiFetch(`/api/volunteer-applications/${ref.dataset.id}/refuse`, { method: "POST" });
      showToast("C'est noté.");
      bLoadApps();
    } catch (err) { showToast("Ça n'a pas pris. Réessaie dans un instant."); }
    return;
  }
  const head = e.target.closest(".b-head");
  if (head) { const id = parseInt(head.dataset.id); mbOpenId = mbOpenId === id ? null : id; bRender(); }
});
document.getElementById("mb-search").addEventListener("input", () => { mbOpenId = null; bRender(); });

bLoadApps();
bLoad();
